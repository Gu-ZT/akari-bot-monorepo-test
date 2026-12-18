"""轻量化多适配器同进程宿主模块。

在单个 Python 进程内以独立异步任务并发托管多个轻量化适配器实例，为每个实例提供独立的
``Info`` 身份作用域、异常隔离与有界指数退避重启，并统一响应停机与取消信号。
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
import importlib
import random
import sys
import time
from typing import Any

from akaribot.core.constants.info import Info, scoped_client_identity
from akaribot.core.logger import Logger

# 单个托管适配器在统计窗口内允许自动重启的最大次数。
DEFAULT_MAX_RESTARTS = 3
# 托管适配器失败计数与退避重置的统计时间窗口，单位为秒。
DEFAULT_RESTART_WINDOW_SECONDS = 60.0
# 托管适配器异常退出后首次重启的基础等待时间，单位为秒。
DEFAULT_RESTART_BASE_DELAY = 0.5
# 托管适配器指数退避重启的等待时间上限，单位为秒。
DEFAULT_RESTART_MAX_DELAY = 10.0
# 托管适配器连续失败时的退避增长倍率。
DEFAULT_RESTART_BACKOFF_FACTOR = 2.0
# 托管适配器退避等待时间的随机抖动比例。
DEFAULT_RESTART_JITTER = 0.2
# 轮询外部跨进程停机事件的间隔时间，单位为秒。
DEFAULT_STOP_POLL_INTERVAL = 0.2
# 宿主收到停机信号后等待各适配器清理完成的最长时间，单位为秒。
DEFAULT_SHUTDOWN_TIMEOUT = 10.0


class AdapterConfigError(RuntimeError):
    """托管适配器缺少有效入口或存在部署配置错误。"""


@dataclass(frozen=True)
class HostedAdapterSpec:
    """描述一个由共享宿主进程托管的适配器实例。

    :param platform: 适配器名称，例如 ``discord``。
    :param instance_id: 实例 ID，空字符串表示默认实例。
    :param platform_name: 平台展示名称，未指定时使用 ``platform``。
    :param client_name: 客户端名称，未指定时按平台展示名称与实例 ID 自动生成。
    :param runner: 可选的异步运行入口，未指定时自动加载 ``akaribot.adapters.<platform>.bot``。
    :param cleanup: 可选的异步清理函数，在每次运行结束或取消时执行。
    """

    platform: str
    instance_id: str = ""
    platform_name: str = ""
    client_name: str = ""
    runner: Callable[[], Awaitable[Any]] | None = None
    cleanup: Callable[[], Awaitable[Any]] | None = None

    @property
    def key(self) -> str:
        """返回该托管适配器在宿主内的唯一标识键。"""
        if self.instance_id:
            return f"{self.platform}-{self.instance_id}"
        return self.platform

    @property
    def resolved_platform_name(self) -> str:
        """返回规范化后的平台展示名称。"""
        return self.platform_name or self.platform

    @property
    def resolved_client_name(self) -> str:
        """返回规范化后的客户端名称。"""
        if self.client_name:
            return self.client_name
        return Info.resolve_client_name(self.resolved_platform_name, self.instance_id)


@dataclass
class AdapterRuntimeState:
    """记录单个托管适配器实例在共享宿主内的运行状态。

    :param spec: 对应的托管适配器规格。
    :param starts: 累计启动次数。
    :param restarts: 累计自动重启次数。
    :param consecutive_failures: 最近连续失败次数。
    :param last_error: 最近一次记录的异常对象。
    :param status: 当前运行状态，取值为 ``pending``、``running``、``backing_off``、``stopped`` 或 ``failed``。
    """

    spec: HostedAdapterSpec
    starts: int = 0
    restarts: int = 0
    consecutive_failures: int = 0
    last_error: BaseException | None = None
    status: str = "pending"


def _load_or_reload_adapter(module_name: str) -> Any:
    existing = sys.modules.get(module_name)
    if existing is not None:
        return importlib.reload(existing)
    return importlib.import_module(module_name)


async def _default_adapter_runner(spec: HostedAdapterSpec) -> None:
    module_name = f"akaribot.adapters.{spec.platform}.bot"
    Logger.info(f"[{spec.resolved_client_name}] Here we go! (shared host)")
    try:
        # 既有适配器入口模块在导入时启动自身事件循环，通过工作线程执行并由 asyncio.to_thread 自动传递上下文变量。
        await asyncio.to_thread(_load_or_reload_adapter, module_name)
    except ModuleNotFoundError as exc:
        if exc.name == module_name:
            raise AdapterConfigError(f"Adapter entry module {module_name!r} not found.") from exc
        raise


class SharedAdapterHost:
    """在单进程内并发托管多个轻量化适配器实例的宿主管理器。

    每个实例拥有独立异步任务、独立的 ``scoped_client_identity`` 上下文与独立的异常重启计数，
    单个适配器异常退出时仅触发自身退避重启，保持同进程其他适配器继续运行。
    """

    def __init__(
        self,
        specs: Sequence[HostedAdapterSpec],
        *,
        stop_event: Any | None = None,
        max_restarts: int = DEFAULT_MAX_RESTARTS,
        restart_window_seconds: float = DEFAULT_RESTART_WINDOW_SECONDS,
        restart_base_delay: float = DEFAULT_RESTART_BASE_DELAY,
        restart_max_delay: float = DEFAULT_RESTART_MAX_DELAY,
        restart_backoff_factor: float = DEFAULT_RESTART_BACKOFF_FACTOR,
        restart_jitter: float = DEFAULT_RESTART_JITTER,
        stop_poll_interval: float = DEFAULT_STOP_POLL_INTERVAL,
        shutdown_timeout: float = DEFAULT_SHUTDOWN_TIMEOUT,
    ) -> None:
        """初始化共享适配器宿主。

        :param specs: 待托管的适配器规格序列。
        :param stop_event: 可选的外部停机事件，支持 ``asyncio.Event`` 与 ``multiprocessing.Event``。
        :param max_restarts: 单个适配器在统计窗口内允许自动重启的最大次数。
        :param restart_window_seconds: 失败统计窗口及稳定运行重置时长，单位为秒。
        :param restart_base_delay: 首次异常重启的基础退避等待时间，单位为秒。
        :param restart_max_delay: 异常重启的退避等待时间上限，单位为秒。
        :param restart_backoff_factor: 连续失败时的退避等待倍率。
        :param restart_jitter: 退避等待时间的随机抖动比例。
        :param stop_poll_interval: 轮询跨进程停机事件的间隔时间，单位为秒。
        :param shutdown_timeout: 停机时等待各适配器清理完成的最长时间，单位为秒。
        """
        self._specs = tuple(specs)
        self._external_stop_event = stop_event
        self._max_restarts = max(0, int(max_restarts))
        self._restart_window_seconds = max(0.0, float(restart_window_seconds))
        self._restart_base_delay = max(0.0, float(restart_base_delay))
        self._restart_max_delay = max(self._restart_base_delay, float(restart_max_delay))
        self._restart_backoff_factor = max(1.0, float(restart_backoff_factor))
        self._restart_jitter = max(0.0, float(restart_jitter))
        self._stop_poll_interval = max(0.01, float(stop_poll_interval))
        self._shutdown_timeout = max(0.05, float(shutdown_timeout))

        self._states: dict[str, AdapterRuntimeState] = {
            spec.key: AdapterRuntimeState(spec=spec) for spec in self._specs
        }
        self._stop_requested = False
        self._stop_event: asyncio.Event | None = None
        self._restart_requested = False

    @property
    def states(self) -> dict[str, AdapterRuntimeState]:
        """返回各托管适配器当前运行状态的浅拷贝映射。"""
        return dict(self._states)

    @property
    def restart_requested(self) -> bool:
        """返回是否有托管适配器发出退出码 33 的全量重启请求。"""
        return self._restart_requested

    def request_stop(self) -> None:
        """请求共享宿主有序停止全部托管适配器。"""
        self._stop_requested = True
        if self._stop_event is not None:
            self._stop_event.set()

    def _next_backoff_delay(self, base_delay: float) -> float:
        if base_delay <= 0.0:
            return 0.0
        if self._restart_jitter <= 0.0:
            return base_delay
        factor = 1.0 + random.uniform(-self._restart_jitter, self._restart_jitter)
        return max(0.0, base_delay * factor)

    async def _wait_stop_or_timeout(self, timeout: float) -> bool:
        assert self._stop_event is not None
        if self._stop_event.is_set():
            return True
        if timeout <= 0.0:
            await asyncio.sleep(0)
            return self._stop_event.is_set()
        try:
            await asyncio.wait_for(self._stop_event.wait(), timeout=timeout)
            return True
        except TimeoutError:
            return self._stop_event.is_set()

    async def _watch_external_stop(self) -> None:
        assert self._stop_event is not None
        if self._external_stop_event is None:
            return
        if isinstance(self._external_stop_event, asyncio.Event):
            await self._external_stop_event.wait()
            self.request_stop()
            return
        while not self._stop_event.is_set():
            if self._external_stop_event.is_set():
                self.request_stop()
                return
            await asyncio.sleep(self._stop_poll_interval)

    async def _invoke_runner(self, spec: HostedAdapterSpec) -> None:
        if spec.runner is not None:
            await spec.runner()
            return
        await _default_adapter_runner(spec)

    async def _invoke_cleanup(self, spec: HostedAdapterSpec) -> None:
        if spec.cleanup is None:
            return
        try:
            await spec.cleanup()
        except Exception:
            Logger.exception(f"[{spec.resolved_client_name}] Hosted adapter cleanup failed:")

    async def _supervise_adapter(self, spec: HostedAdapterSpec, state: AdapterRuntimeState) -> None:
        assert self._stop_event is not None
        failure_times: list[float] = []
        delay = self._restart_base_delay

        while not self._stop_event.is_set():
            state.starts += 1
            state.status = "running"
            started_at = time.monotonic()
            error: BaseException | None = None
            try:
                with scoped_client_identity(
                    client_name=spec.resolved_client_name,
                    platform_name=spec.resolved_platform_name,
                    instance_id=spec.instance_id,
                ):
                    try:
                        await self._invoke_runner(spec)
                    finally:
                        await self._invoke_cleanup(spec)
            except asyncio.CancelledError:
                if state.status in {"pending", "running", "backing_off"}:
                    state.status = "stopped"
                raise
            except SystemExit as exc:
                if exc.code in (None, 0):
                    state.status = "stopped"
                    return
                if exc.code == 33:
                    state.status = "stopped"
                    self._restart_requested = True
                    self.request_stop()
                    return
                if exc.code == 78:
                    state.last_error = exc
                    state.status = "failed"
                    Logger.error(f"[{spec.resolved_client_name}] Hosted adapter exited with config error (78).")
                    return
                error = exc
            except AdapterConfigError as exc:
                state.last_error = exc
                state.status = "failed"
                Logger.error(f"[{spec.resolved_client_name}] {exc}")
                return
            except Exception as exc:
                Logger.exception(f"[{spec.resolved_client_name}] Hosted adapter crashed:")
                error = exc
            else:
                state.status = "stopped"
                return

            now = time.monotonic()
            if self._restart_window_seconds > 0.0 and now - started_at >= self._restart_window_seconds:
                failure_times.clear()
                delay = self._restart_base_delay
                state.consecutive_failures = 0
            if self._restart_window_seconds > 0.0:
                failure_times = [ts for ts in failure_times if now - ts <= self._restart_window_seconds]
            failure_times.append(now)
            state.consecutive_failures += 1
            state.last_error = error

            if len(failure_times) > self._max_restarts or self._stop_event.is_set():
                state.status = "failed"
                Logger.error(
                    f"[{spec.resolved_client_name}] Hosted adapter exceeded max restarts "
                    f"({self._max_restarts}), aborting restart."
                )
                return

            state.status = "backing_off"
            wait_seconds = self._next_backoff_delay(delay)
            delay = min(delay * self._restart_backoff_factor, self._restart_max_delay)
            Logger.warning(
                f"[{spec.resolved_client_name}] Restarting hosted adapter in {wait_seconds:.2f}s "
                f"(attempt {len(failure_times)}/{self._max_restarts})."
            )
            if await self._wait_stop_or_timeout(wait_seconds):
                state.status = "stopped"
                return
            state.restarts += 1

        if state.status in {"pending", "running", "backing_off"}:
            state.status = "stopped"

    async def _await_all(self, tasks: list[asyncio.Task[None]]) -> None:
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _cancel_and_drain(
        self,
        adapter_tasks: list[asyncio.Task[None]],
        all_adapters_task: asyncio.Task[None],
    ) -> None:
        for task in adapter_tasks:
            if not task.done():
                task.cancel()
        try:
            await asyncio.wait_for(asyncio.shield(all_adapters_task), timeout=self._shutdown_timeout)
        except TimeoutError:
            Logger.warning("Timed out waiting for hosted adapters to finish shutdown.")
            if not all_adapters_task.done():
                all_adapters_task.cancel()
                await asyncio.gather(all_adapters_task, return_exceptions=True)

    async def run(self) -> dict[str, AdapterRuntimeState]:
        """并发运行全部托管适配器，直至所有任务结束或收到停机信号。

        :return: 以适配器标识键为索引的运行状态字典。
        """
        if not self._specs:
            return {}

        self._stop_event = asyncio.Event()
        if self._stop_requested:
            self._stop_event.set()

        adapter_tasks = [
            asyncio.create_task(
                self._supervise_adapter(spec, self._states[spec.key]),
                name=f"adapter-host:{spec.resolved_client_name}",
            )
            for spec in self._specs
        ]
        all_adapters_task = asyncio.create_task(self._await_all(adapter_tasks), name="adapter-host:supervisor")
        stop_waiter = asyncio.create_task(self._stop_event.wait(), name="adapter-host:stop-waiter")
        external_watcher = (
            asyncio.create_task(self._watch_external_stop(), name="adapter-host:stop-watcher")
            if self._external_stop_event is not None
            else None
        )

        try:
            done, _ = await asyncio.wait(
                {all_adapters_task, stop_waiter},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if stop_waiter in done and not all_adapters_task.done():
                await self._cancel_and_drain(adapter_tasks, all_adapters_task)
        except asyncio.CancelledError:
            self.request_stop()
            await self._cancel_and_drain(adapter_tasks, all_adapters_task)
            raise
        finally:
            helpers = [task for task in (stop_waiter, external_watcher) if task is not None]
            for helper in helpers:
                if not helper.done():
                    helper.cancel()
            if helpers:
                await asyncio.gather(*helpers, return_exceptions=True)
            if not all_adapters_task.done():
                all_adapters_task.cancel()
                await asyncio.gather(all_adapters_task, return_exceptions=True)

        return dict(self._states)


__all__ = [
    "AdapterConfigError",
    "AdapterRuntimeState",
    "DEFAULT_MAX_RESTARTS",
    "DEFAULT_RESTART_BACKOFF_FACTOR",
    "DEFAULT_RESTART_BASE_DELAY",
    "DEFAULT_RESTART_JITTER",
    "DEFAULT_RESTART_MAX_DELAY",
    "DEFAULT_RESTART_WINDOW_SECONDS",
    "DEFAULT_SHUTDOWN_TIMEOUT",
    "DEFAULT_STOP_POLL_INTERVAL",
    "HostedAdapterSpec",
    "SharedAdapterHost",
]
