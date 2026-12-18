"""服务器清理和重启模块。"""

import asyncio
import sys
from collections.abc import Callable

from tortoise import Tortoise

from akaribot.core.logger import Logger
from akaribot.core.module_runtime import ModuleRuntimeManager
from akaribot.core.queue.server import JobQueueServer
from akaribot.core.scheduler import SchedulerLifecycle
from akaribot.core.utils.web_render import close_web_render
from .background_tasks import stop_background_task
from .lifecycle import BackgroundTaskLifecycle

# 通知守护进程重启全部子进程的约定退出码，与 core.entrypoints.run 保持一致。
RESTART_EXIT_CODE = 33
# 延迟触发主循环停止的秒数，为发起重启的 RPC 任务预留返回响应的时间窗口。
RESTART_TRIGGER_DELAY_SECONDS = 0.05

_restart_task: asyncio.Task | None = None
_restart_requested: bool = False
_restart_trigger: Callable[[], None] | None = None
_restart_trigger_handle: asyncio.TimerHandle | None = None


def register_restart_trigger(trigger: Callable[[], None] | None) -> None:
    """注册或清除用于唤醒服务端主循环执行重启退出的回调函数。

    :param trigger: 唤醒服务端主循环的无参数回调函数，传入 ``None`` 表示清除注册。
    """
    global _restart_trigger
    _restart_trigger = trigger


def is_restart_requested() -> bool:
    """返回当前服务端是否已收到重启请求。"""
    return _restart_requested


def reset_restart_state() -> None:
    """重置当前进程内的重启请求状态并取消尚未触发的延迟回调。"""
    global _restart_task, _restart_requested, _restart_trigger_handle
    if _restart_trigger_handle is not None:
        _restart_trigger_handle.cancel()
        _restart_trigger_handle = None
    _restart_task = None
    _restart_requested = False


def _invoke_restart_trigger() -> None:
    global _restart_trigger_handle
    _restart_trigger_handle = None
    if _restart_trigger is not None:
        _restart_trigger()


def request_restart(*, delay: float = 0.0) -> bool:
    """确保同一时间仅受理 1 次服务端重启请求，并通知主循环协作式退出。

    :param delay: 触发主循环退出的延迟秒数，大于 0 时预留时间供当前 RPC 发送响应。
    :return: 首次受理重启请求返回 ``True``，已有重启请求正在执行时返回 ``False``。
    """
    global _restart_requested, _restart_trigger_handle
    if _restart_requested:
        return False
    _restart_requested = True
    if _restart_trigger is None:
        return True
    if delay > 0:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            _invoke_restart_trigger()
        else:
            _restart_trigger_handle = loop.call_later(delay, _invoke_restart_trigger)
    else:
        _invoke_restart_trigger()
    return True


async def cleanup_sessions():
    """清理服务器资源。"""
    Logger.warning("Cleaning up sessions...")
    SchedulerLifecycle.begin_shutdown()
    # 先关闭新操作入口并等待已开始认领任务的轮询结束。轮询器仍继续回收
    # 执行中 RPC 的远端结果，供后续取消任务时释放平台上下文。
    await JobQueueServer.begin_shutdown()
    # 队列处理器可能持有 Scheduler 维护锁，也可能在退出路径创建独立任务。
    # 先取消并等待它们，再关闭 Scheduler，最后统一清理所有已注册后台任务。
    await JobQueueServer.cancel_process_tasks()
    try:
        await SchedulerLifecycle.shutdown()
    except Exception:
        Logger.exception("Failed to stop scheduler cleanly.")
    try:
        await stop_background_task()
    except Exception:
        Logger.exception("Failed to stop background initialization cleanly.")
    await ModuleRuntimeManager.shutdown()
    # 注册项可能持有 MessageSession 上下文，需要在停止轮询器之前取消。
    # 仅实际导入过的组件会注册清理项，关闭阶段避免为清理额外导入模块。
    await BackgroundTaskLifecycle.run_cleanup()
    # 必须保留全局队列表，因为同一 service 的其他 Server 实例仍可能依赖其中的任务。
    async with JobQueueServer.shutdown_window():
        # 独立任务的上下文已经释放，后续不需要继续轮询远端结果。先停止轮询器，
        # 再在持有 _poll_lock 时关闭依赖，避免窗口退出后轮询已关闭的数据库。
        await JobQueueServer.stop_job_queue()
        try:
            await asyncio.wait_for(close_web_render(), timeout=10)
        except TimeoutError:
            Logger.warning("Timed out while closing WebRender.")
        except Exception:
            Logger.exception("Failed to close WebRender cleanly.")
        try:
            await Tortoise.close_connections()
        except Exception:
            Logger.exception("Failed to close database connections cleanly.")


async def restart(*, delay: float = RESTART_TRIGGER_DELAY_SECONDS):
    """触发服务器协作式重启，并由主入口以退出码 33 正常退出。

    :param delay: 在主循环托管模式下延迟唤醒主循环的秒数。
    """
    global _restart_task
    if _restart_trigger is not None:
        request_restart(delay=delay)
        return
    # 未挂载服务端主循环时进入回退路径，执行清理后仍通过 sys.exit 正常结束进程。
    _restart_task = asyncio.current_task()
    request_restart(delay=0.0)
    await cleanup_sessions()
    sys.exit(RESTART_EXIT_CODE)


async def _wait_for_restart_exit() -> None:
    task = _restart_task
    if task is not None and task is not asyncio.current_task():
        await asyncio.shield(task)
