"""轻量化多适配器共享宿主模式单元测试。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import os
from pathlib import Path
from unittest.mock import patch

import bot as daemon
from akaribot.core.client.host import AdapterConfigError, HostedAdapterSpec, SharedAdapterHost
from akaribot.core.config.core import CoreConfig
from akaribot.core.config.jobqueue import JobQueueConfig, JobQueueSecretConfig
from akaribot.core.constants.info import Info, scoped_client_identity
from akaribot.core.registry import PackageEntry, PackageManifest, PackageRegistry
from akaribot.testing import Tester, func_case
from akaribot.testing.mock.config import mock_config


def _adapter_instance(platform: str, platform_name: str, instance_id: str = "") -> daemon.AdapterInstance:
    table = f"bot_{platform}-{instance_id}" if instance_id else f"bot_{platform}"
    return daemon.AdapterInstance(
        platform=platform,
        instance_id=instance_id,
        client_name=Info.resolve_client_name(platform_name, instance_id),
        table=table,
    )


async def _test_scoped_client_identity_isolation() -> bool:
    saved = (Info.client_name, Info.platform_name, Info.instance_id)
    try:
        Info.client_name = "GlobalClient"
        Info.platform_name = "GlobalPlatform"
        Info.instance_id = "base"

        with patch.object(Info, "client_name", "PatchedClient"):
            if Info.client_name != "PatchedClient":
                return False
        if Info.client_name != "GlobalClient":
            return False

        barrier = asyncio.Event()
        seen: dict[str, list[tuple[str, str, str]]] = {"a": [], "b": []}
        ready = 0

        async def worker(tag: str, platform_name: str, instance_id: str, mutated_client: str) -> None:
            nonlocal ready
            with scoped_client_identity(platform_name=platform_name, instance_id=instance_id):
                seen[tag].append((Info.client_name, Info.platform_name, Info.instance_id))
                ready += 1
                if ready == 2:
                    barrier.set()
                await barrier.wait()
                await asyncio.sleep(0)
                Info.client_name = mutated_client
                seen[tag].append((Info.client_name, Info.platform_name, Info.instance_id))
                thread_snapshot = await asyncio.to_thread(
                    lambda: (Info.client_name, Info.platform_name, Info.instance_id)
                )
                seen[tag].append(thread_snapshot)

        await asyncio.gather(
            worker("a", "Discord", "alt", "Discord-mutated"),
            worker("b", "Kook", "", "Kook-mutated"),
        )

        return (
            seen["a"]
            == [
                ("Discord-alt", "Discord", "alt"),
                ("Discord-mutated", "Discord", "alt"),
                ("Discord-mutated", "Discord", "alt"),
            ]
            and seen["b"]
            == [
                ("Kook", "Kook", ""),
                ("Kook-mutated", "Kook", ""),
                ("Kook-mutated", "Kook", ""),
            ]
            and (Info.client_name, Info.platform_name, Info.instance_id) == ("GlobalClient", "GlobalPlatform", "base")
        )
    finally:
        Info.client_name, Info.platform_name, Info.instance_id = saved


def _test_plan_adapter_processes_rules() -> bool:
    discord = _adapter_instance("discord", "Discord")
    kook = _adapter_instance("kook", "Kook")
    telegram = _adapter_instance("telegram", "Telegram")
    web = _adapter_instance("web", "Web")
    matrix = _adapter_instance("matrix", "Matrix")

    disabled_plan = daemon.plan_adapter_processes(
        [discord, kook, telegram, web],
        shared_host=False,
        isolated_adapters=["telegram"],
    )
    single_candidate_plan = daemon.plan_adapter_processes(
        [discord, telegram, web],
        shared_host=True,
        isolated_adapters=["telegram"],
    )
    shared_plan = daemon.plan_adapter_processes(
        [discord, kook, telegram, web],
        shared_host=True,
        isolated_adapters=["telegram"],
    )
    web_always_isolated_plan = daemon.plan_adapter_processes(
        [discord, kook, web],
        shared_host=True,
        isolated_adapters=[],
    )
    normalized_plan = daemon.plan_adapter_processes(
        [discord, kook, telegram, matrix],
        shared_host=True,
        isolated_adapters=[" TELEGRAM ", "Matrix"],
    )

    return (
        disabled_plan.isolated == (discord, kook, telegram, web)
        and disabled_plan.shared == ()
        and single_candidate_plan.isolated == (discord, telegram, web)
        and single_candidate_plan.shared == ()
        and shared_plan.isolated == (telegram, web)
        and shared_plan.shared == (discord, kook)
        and web_always_isolated_plan.isolated == (web,)
        and web_always_isolated_plan.shared == (discord, kook)
        and normalized_plan.isolated == (telegram, matrix)
        and normalized_plan.shared == (discord, kook)
    )


async def _test_shared_host_runs_two_adapters_concurrently_and_stops_cleanly() -> bool:
    external_stop = asyncio.Event()
    observed: dict[str, list[tuple[str, str, str]]] = {"discord": [], "kook": []}
    cleaned: list[tuple[str, str]] = []
    both_started = {"discord": asyncio.Event(), "kook": asyncio.Event()}

    def make_runner(key: str):
        async def runner() -> None:
            observed[key].append((Info.client_name, Info.platform_name, Info.instance_id))
            both_started[key].set()
            await asyncio.gather(both_started["discord"].wait(), both_started["kook"].wait())
            await asyncio.sleep(0)
            observed[key].append((Info.client_name, Info.platform_name, Info.instance_id))
            await asyncio.Future()

        return runner

    def make_cleanup(key: str):
        async def cleanup() -> None:
            cleaned.append((key, Info.client_name))

        return cleanup

    host = SharedAdapterHost(
        [
            HostedAdapterSpec(
                platform="discord",
                instance_id="alt",
                platform_name="Discord",
                runner=make_runner("discord"),
                cleanup=make_cleanup("discord"),
            ),
            HostedAdapterSpec(
                platform="kook",
                instance_id="",
                platform_name="Kook",
                runner=make_runner("kook"),
                cleanup=make_cleanup("kook"),
            ),
        ],
        stop_event=external_stop,
        restart_jitter=0.0,
    )

    async def trigger_stop() -> None:
        await asyncio.gather(both_started["discord"].wait(), both_started["kook"].wait())
        await asyncio.sleep(0.01)
        external_stop.set()

    stopper = asyncio.create_task(trigger_stop())
    try:
        states = await host.run()
    finally:
        await stopper

    return (
        observed["discord"] == [("Discord-alt", "Discord", "alt"), ("Discord-alt", "Discord", "alt")]
        and observed["kook"] == [("Kook", "Kook", ""), ("Kook", "Kook", "")]
        and set(cleaned) == {("discord", "Discord-alt"), ("kook", "Kook")}
        and states["discord-alt"].status == "stopped"
        and states["discord-alt"].starts == 1
        and states["kook"].status == "stopped"
        and states["kook"].starts == 1
    )


async def _test_shared_host_restarts_flaky_adapter_without_disrupting_sibling() -> bool:
    flaky_attempts = 0
    flaky_recovered = asyncio.Event()
    flaky_cleanups = 0
    sibling_ticks = 0
    sibling_identities: set[tuple[str, str, str]] = set()

    async def flaky_runner() -> None:
        nonlocal flaky_attempts
        flaky_attempts += 1
        if flaky_attempts <= 2:
            raise RuntimeError(f"transient boom #{flaky_attempts}")
        flaky_recovered.set()
        await asyncio.Future()

    async def flaky_cleanup() -> None:
        nonlocal flaky_cleanups
        flaky_cleanups += 1

    async def healthy_runner() -> None:
        nonlocal sibling_ticks
        while True:
            sibling_ticks += 1
            sibling_identities.add((Info.client_name, Info.platform_name, Info.instance_id))
            await asyncio.sleep(0.005)

    host = SharedAdapterHost(
        [
            HostedAdapterSpec(
                platform="milky",
                platform_name="QQ",
                runner=flaky_runner,
                cleanup=flaky_cleanup,
            ),
            HostedAdapterSpec(
                platform="satori",
                platform_name="Satori",
                runner=healthy_runner,
            ),
        ],
        max_restarts=3,
        restart_base_delay=0.01,
        restart_max_delay=0.02,
        restart_jitter=0.0,
    )

    async def stop_after_recovery() -> None:
        await asyncio.wait_for(flaky_recovered.wait(), timeout=2.0)
        await asyncio.sleep(0.01)
        host.request_stop()

    stopper = asyncio.create_task(stop_after_recovery())
    try:
        states = await host.run()
    finally:
        await stopper

    return (
        states["milky"].starts == 3
        and states["milky"].restarts == 2
        and states["milky"].status == "stopped"
        and flaky_cleanups == 3
        and states["satori"].starts == 1
        and states["satori"].restarts == 0
        and states["satori"].status == "stopped"
        and sibling_ticks >= 2
        and sibling_identities == {("Satori", "Satori", "")}
    )


async def _test_shared_host_exhausted_failure_and_special_exit_codes() -> bool:
    broken_exhausted = asyncio.Event()
    sibling_ticks_after_failure = 0

    async def always_fail() -> None:
        raise RuntimeError("persistent failure")

    async def steady_sibling() -> None:
        nonlocal sibling_ticks_after_failure
        while True:
            if host.states["discord"].status == "failed":
                sibling_ticks_after_failure += 1
                if sibling_ticks_after_failure >= 3:
                    broken_exhausted.set()
                    host.request_stop()
                    return
            await asyncio.sleep(0.005)

    host = SharedAdapterHost(
        [
            HostedAdapterSpec(platform="discord", platform_name="Discord", runner=always_fail),
            HostedAdapterSpec(platform="kook", platform_name="Kook", runner=steady_sibling),
        ],
        max_restarts=2,
        restart_base_delay=0.005,
        restart_max_delay=0.01,
        restart_jitter=0.0,
    )
    states = await asyncio.wait_for(host.run(), timeout=3.0)

    config_fail_runs = 0

    async def bad_config_runner() -> None:
        nonlocal config_fail_runs
        config_fail_runs += 1
        raise AdapterConfigError("missing entry")

    async def restart_signal_runner() -> None:
        raise SystemExit(33)

    config_host = SharedAdapterHost(
        [HostedAdapterSpec(platform="broken", platform_name="Broken", runner=bad_config_runner)],
        max_restarts=3,
        restart_base_delay=0.005,
        restart_jitter=0.0,
    )
    config_states = await config_host.run()

    restart_host = SharedAdapterHost(
        [
            HostedAdapterSpec(platform="satori", platform_name="Satori", runner=restart_signal_runner),
            HostedAdapterSpec(platform="milky", platform_name="QQ", runner=lambda: asyncio.Future()),
        ],
        restart_jitter=0.0,
    )
    restart_states = await asyncio.wait_for(restart_host.run(), timeout=2.0)

    return (
        broken_exhausted.is_set()
        and states["discord"].status == "failed"
        and states["discord"].starts == 3
        and states["discord"].restarts == 2
        and isinstance(states["discord"].last_error, RuntimeError)
        and states["kook"].status == "stopped"
        and states["kook"].starts == 1
        and sibling_ticks_after_failure >= 3
        and config_fail_runs == 1
        and config_states["broken"].status == "failed"
        and restart_host.restart_requested is True
        and restart_states["satori"].status == "stopped"
        and restart_states["milky"].status == "stopped"
    )


class _FakeEvent:
    def __init__(self) -> None:
        self.is_set = False

    def set(self) -> None:
        self.is_set = True

    def wait(self, timeout: float | None = None) -> bool:
        del timeout
        return self.is_set


@dataclass
class _FakeProcess:
    target: object
    args: tuple
    name: str
    daemon: bool
    pid: int
    started: bool = False
    closed: bool = False
    terminated: bool = False
    killed: bool = False

    @property
    def exitcode(self) -> int | None:
        if self.name == "server":
            return 0
        return None

    def start(self) -> None:
        self.started = True

    def is_alive(self) -> bool:
        return self.started and self.exitcode is None and not self.terminated and not self.killed

    def join(self, timeout: float | None = None) -> None:
        del timeout

    def terminate(self) -> None:
        self.terminated = True

    def kill(self) -> None:
        self.killed = True

    def close(self) -> None:
        self.closed = True


class _FakeContext:
    def __init__(self) -> None:
        self.created: list[_FakeProcess] = []

    @staticmethod
    def Event() -> _FakeEvent:
        return _FakeEvent()

    def Process(self, target, args=(), name=None, daemon=False) -> _FakeProcess:
        process = _FakeProcess(
            target=target,
            args=tuple(args),
            name=name or "unnamed",
            daemon=daemon,
            pid=2000 + len(self.created),
        )
        self.created.append(process)
        return process


def _fake_adapters_map():
    return {
        name: PackageEntry(
            kind="adapter",
            name=name,
            dist_name="",
            version="0+local",
            import_path=f"akaribot.adapters.{name}",
            root=Path("."),
            manifest=PackageManifest(),
        )
        for name in ("discord", "kook", "telegram", "web")
    }


async def _test_daemon_run_bot_merges_lightweight_adapters_when_enabled() -> bool:
    discord = _adapter_instance("discord", "Discord")
    kook = _adapter_instance("kook", "Kook")
    telegram = _adapter_instance("telegram", "Telegram")
    web = _adapter_instance("web", "Web")
    context = _FakeContext()

    original_readonly = os.environ.get(daemon.CONFIG_READONLY_ENV)
    original_i18n_cache = os.environ.get("AKARI_BOT_I18N_CACHE_DIR")
    daemon.processes.clear()
    daemon.disabled_bots.clear()
    daemon.server_stop_event = None
    daemon.jobqueue_hub_stop_event = None
    daemon.adapters_host_stop_event = None
    try:
        with (
            patch.object(daemon.multiprocessing, "get_context", return_value=context),
            patch.object(PackageRegistry, "adapters", side_effect=_fake_adapters_map),
            patch.object(daemon, "discover_adapter_instances", return_value=[discord, kook, telegram, web]),
            patch.object(daemon, "check_instance_conflicts"),
            mock_config(CoreConfig, shared_adapter_host=True, isolated_adapters=["telegram"]),
            mock_config(
                JobQueueConfig,
                jobqueue_backend="websocket",
                jobqueue_websocket_mode="external",
                jobqueue_websocket_url="ws://127.0.0.1:8765/jobqueue",
                jobqueue_websocket_queue_size=1000,
                jobqueue_websocket_max_message_bytes=1048576,
                jobqueue_websocket_command_timeout=10,
            ),
            mock_config(JobQueueSecretConfig, jobqueue_websocket_token=""),
        ):
            try:
                await daemon.run_bot()
            except SystemExit as exc:
                terminal_code = exc.code
            else:
                return False

        names = [process.name for process in context.created]
        host_proc = next((p for p in context.created if p.name == daemon.SHARED_ADAPTER_HOST_PROCESS_NAME), None)
        if host_proc is None:
            return False

        cleanup_calls: list[tuple[str, object]] = []
        with patch.object(
            daemon,
            "terminate_process",
            side_effect=lambda ps, event=None, graceful_timeout=10: cleanup_calls.append((ps.name, event)),
        ):
            daemon.cleanup_processes()

        return (
            terminal_code == 0
            and names == ["Telegram", "Web", daemon.SHARED_ADAPTER_HOST_PROCESS_NAME, "server"]
            and host_proc.target is daemon.adapters_host_go
            and list(host_proc.args[0]) == [discord, kook]
            and [name for name, _ in cleanup_calls][-1] == "server"
            and any(
                name == daemon.SHARED_ADAPTER_HOST_PROCESS_NAME and event is not None for name, event in cleanup_calls
            )
            and daemon.adapters_host_stop_event is None
        )
    finally:
        daemon.processes.clear()
        daemon.disabled_bots.clear()
        daemon.server_stop_event = None
        daemon.jobqueue_hub_stop_event = None
        daemon.adapters_host_stop_event = None
        if original_readonly is None:
            os.environ.pop(daemon.CONFIG_READONLY_ENV, None)
        else:
            os.environ[daemon.CONFIG_READONLY_ENV] = original_readonly
        if original_i18n_cache is None:
            os.environ.pop("AKARI_BOT_I18N_CACHE_DIR", None)
        else:
            os.environ["AKARI_BOT_I18N_CACHE_DIR"] = original_i18n_cache


@func_case
async def test_shared_adapter_host(tester: Tester):
    """轻量化多适配器共享宿主模式的上下文隔离、分组调度与异常重启测试。"""
    await tester.test(_test_scoped_client_identity_isolation, "scoped_client_identity 并发协程隔离与原始值回退")
    await tester.test(_test_plan_adapter_processes_rules, "plan_adapter_processes 进程分组策略")
    await tester.test(
        _test_shared_host_runs_two_adapters_concurrently_and_stops_cleanly,
        "双模拟适配器同进程并发运行与有序停机",
    )
    await tester.test(
        _test_shared_host_restarts_flaky_adapter_without_disrupting_sibling,
        "单适配器异常独立退避重启不影响同进程其他适配器",
    )
    await tester.test(
        _test_shared_host_exhausted_failure_and_special_exit_codes,
        "单适配器超限失败隔离与特殊退出码处理",
    )
    await tester.test(
        _test_daemon_run_bot_merges_lightweight_adapters_when_enabled,
        "守护进程启用共享宿主后合并轻量化适配器并有序清理",
    )
    return tester
