"""JobQueue WebSocket Hub 守护进程启动顺序测试。"""

import asyncio
import json
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch

import bot as daemon
from akaribot.core.config.jobqueue import JobQueueConfig, JobQueueSecretConfig
from akaribot.core.registry import PackageEntry, PackageManifest, PackageRegistry
from akaribot.testing import func_case, Tester
from akaribot.testing.mock.config import mock_config


class _FakeEvent:
    def __init__(self):
        self.is_set = False

    def set(self) -> None:
        self.is_set = True

    def wait(self, timeout: float | None = None) -> bool:
        del timeout
        return self.is_set


@dataclass
class _FakeProcess:
    context: "_FakeContext"
    target: object
    args: tuple
    name: str
    daemon: bool
    pid: int = 1000
    started: bool = False
    closed: bool = False
    terminated: bool = False
    killed: bool = False

    @property
    def exitcode(self) -> int | None:
        if self.name == "jobqueue-hub" and not self.context.hub_ready:
            return 7
        if self.name == "server":
            return 0
        return None

    def start(self) -> None:
        self.started = True
        if self.name == "jobqueue-hub" and self.context.hub_ready and len(self.args) > 1:
            self.args[1].set()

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
    def __init__(self, *, hub_ready: bool = True):
        self.hub_ready = hub_ready
        self.created: list[_FakeProcess] = []

    @staticmethod
    def Event() -> _FakeEvent:
        return _FakeEvent()

    def Process(self, target, args=(), name=None, daemon=False) -> _FakeProcess:
        process = _FakeProcess(
            context=self,
            target=target,
            args=tuple(args),
            name=name or "unnamed",
            daemon=daemon,
            pid=1000 + len(self.created),
        )
        self.created.append(process)
        return process


_TEST_PLATFORM = "test-platform"


def _fake_adapters():
    return {
        _TEST_PLATFORM: PackageEntry(
            kind="adapter",
            name=_TEST_PLATFORM,
            dist_name="",
            version="0+local",
            import_path=f"akaribot.adapters.{_TEST_PLATFORM}",
            root=Path("."),
            manifest=PackageManifest(),
        )
    }


async def _run_daemon_once(*, backend: str, mode: str, hub_ready: bool = True):
    context = _FakeContext(hub_ready=hub_ready)
    original_readonly = os.environ.get(daemon.CONFIG_READONLY_ENV)
    original_i18n_cache = os.environ.get("AKARI_BOT_I18N_CACHE_DIR")
    daemon.processes.clear()
    daemon.disabled_bots.clear()
    daemon.server_stop_event = None
    daemon.jobqueue_hub_stop_event = None
    try:
        with (
            patch.object(daemon.multiprocessing, "get_context", return_value=context),
            patch.object(PackageRegistry, "adapters", side_effect=_fake_adapters),
            # 实例发现依赖 bot_* 配置表，合成适配器无配置表。该用例仅验证守护进程的启动顺序，直接指定已启用实例。
            patch.object(
                daemon,
                "discover_adapter_instances",
                return_value=[
                    daemon.AdapterInstance(
                        platform=_TEST_PLATFORM,
                        instance_id="",
                        client_name=_TEST_PLATFORM,
                        table=f"bot_{_TEST_PLATFORM}",
                    )
                ],
            ),
            mock_config(
                JobQueueConfig,
                jobqueue_backend=backend,
                jobqueue_websocket_mode=mode,
                jobqueue_websocket_url="ws://127.0.0.1:8765/jobqueue",
                jobqueue_websocket_queue_size=1000,
                jobqueue_websocket_max_message_bytes=1048576,
                jobqueue_websocket_command_timeout=10,
            ),
            mock_config(JobQueueSecretConfig, jobqueue_websocket_token=""),
        ):
            try:
                await daemon.run_bot()
            except (RuntimeError, SystemExit, TypeError, ValueError) as exc:
                return context, exc
            raise AssertionError("Daemon orchestration returned without a terminal condition")
    finally:
        daemon.processes.clear()
        daemon.disabled_bots.clear()
        daemon.server_stop_event = None
        daemon.jobqueue_hub_stop_event = None
        if original_readonly is None:
            os.environ.pop(daemon.CONFIG_READONLY_ENV, None)
        else:
            os.environ[daemon.CONFIG_READONLY_ENV] = original_readonly
        if original_i18n_cache is None:
            os.environ.pop("AKARI_BOT_I18N_CACHE_DIR", None)
        else:
            os.environ["AKARI_BOT_I18N_CACHE_DIR"] = original_i18n_cache


async def _test_embedded_hub_starts_before_peers():
    context, terminal = await _run_daemon_once(backend="websocket", mode="embedded")
    names = [process.name for process in context.created]
    return (
        isinstance(terminal, SystemExit)
        and terminal.code == 0
        and names
        == [
            "jobqueue-hub",
            "test-platform",
            "server",
        ]
    )


async def _test_external_and_database_backends_skip_hub():
    external, external_terminal = await _run_daemon_once(backend="websocket", mode="external")
    database, database_terminal = await _run_daemon_once(backend="database", mode="invalid")
    return (
        isinstance(external_terminal, SystemExit)
        and external_terminal.code == 0
        and [process.name for process in external.created] == ["test-platform", "server"]
        and isinstance(database_terminal, SystemExit)
        and database_terminal.code == 0
        and [process.name for process in database.created] == ["test-platform", "server"]
    )


async def _test_embedded_hub_start_failure_rolls_back():
    context, terminal = await _run_daemon_once(backend="websocket", mode="embedded", hub_ready=False)
    return (
        isinstance(terminal, RuntimeError)
        and [process.name for process in context.created] == ["jobqueue-hub"]
        and context.created[0].closed
    )


async def _test_invalid_websocket_mode_fails_before_starting_processes():
    context, terminal = await _run_daemon_once(backend="websocket", mode="automatic")
    return isinstance(terminal, ValueError) and not context.created


def _test_sqlite_database_backend_warns_without_changing_selection():
    with patch.object(daemon.Logger, "warning") as warning:
        warned = daemon.warn_if_database_jobqueue_uses_sqlite(" database ", " SQLITE ")
    return (
        warned
        and warning.call_count == 1
        and "database is locked" in warning.call_args.args[0]
        and 'jobqueue_backend = "websocket"' in warning.call_args.args[0]
    )


def _test_cleanup_keeps_hub_until_last():
    context = _FakeContext()
    bot_process = context.Process(daemon.go, name="test-platform", daemon=True)
    server_process = context.Process(daemon.server_go, name="server", daemon=True)
    hub_process = context.Process(daemon.jobqueue_hub_go, name="jobqueue-hub", daemon=True)
    for process in (hub_process, server_process, bot_process):
        process.start()
    daemon.processes[:] = [hub_process, server_process, bot_process]
    server_event = _FakeEvent()
    hub_event = _FakeEvent()
    daemon.server_stop_event = server_event
    daemon.jobqueue_hub_stop_event = hub_event
    calls = []

    def record(process, graceful_event=None, graceful_timeout=10):
        calls.append((process.name, graceful_event, graceful_timeout))

    try:
        with patch.object(daemon, "terminate_process", side_effect=record):
            daemon.cleanup_processes()
        return (
            [name for name, _, _ in calls] == ["test-platform", "server", "jobqueue-hub"]
            and calls[0][1] is None
            and calls[1][1] is server_event
            and calls[2][1] is hub_event
            and daemon.processes == []
            and daemon.server_stop_event is None
            and daemon.jobqueue_hub_stop_event is None
        )
    finally:
        daemon.processes.clear()
        daemon.server_stop_event = None
        daemon.jobqueue_hub_stop_event = None


async def _test_isolated_adapters_get_stop_event_and_server_timeout():
    context = _FakeContext(hub_ready=True)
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
            patch.object(PackageRegistry, "adapters", side_effect=_fake_adapters),
            patch.object(
                daemon,
                "discover_adapter_instances",
                return_value=[
                    daemon.AdapterInstance(
                        platform=_TEST_PLATFORM,
                        instance_id="",
                        client_name=_TEST_PLATFORM,
                        table=f"bot_{_TEST_PLATFORM}",
                    )
                ],
            ),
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
            except SystemExit:
                pass
            adapter_proc = next(proc for proc in context.created if proc.name == _TEST_PLATFORM)
            adapter_event = getattr(adapter_proc, "akari_stop_event", None)
            calls: list[tuple[str, object, float]] = []
            with patch.object(
                daemon,
                "terminate_process",
                side_effect=lambda ps, event=None, timeout=10: calls.append((ps.name, event, timeout)),
            ):
                daemon.cleanup_processes()
        return (
            adapter_event is not None
            and len(adapter_proc.args) == 5
            and adapter_proc.args[4] is adapter_event
            and calls[0] == (_TEST_PLATFORM, adapter_event, daemon.ADAPTER_GRACEFUL_TIMEOUT)
            and calls[1][0] == "server"
            and calls[1][2] == daemon.SERVER_GRACEFUL_TIMEOUT
            and daemon.SERVER_GRACEFUL_TIMEOUT > 10.0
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


def _test_reexec_self_clears_readonly_closes_lock_and_invokes_execv():
    from akaribot.core.entrypoints import run as run_module

    class _FakeLock:
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

    fake_lock = _FakeLock()
    recorded: list[tuple[str, list[str]]] = []
    original_lock = run_module._lock_file
    original_readonly = os.environ.get(run_module.CONFIG_READONLY_ENV)
    os.environ[run_module.CONFIG_READONLY_ENV] = "1"
    run_module._lock_file = fake_lock
    try:
        with (
            patch.object(run_module, "binary_mode", False),
            patch.object(
                sys, "orig_argv", [".venv/bin/python", "-m", "akaribot.core.entrypoints.run", "--adapter", "web"]
            ),
            patch.object(os, "execv", side_effect=lambda exe, argv: recorded.append((exe, list(argv)))),
        ):
            run_module._reexec_self()
        return (
            fake_lock.closed
            and run_module._lock_file is None
            and run_module.CONFIG_READONLY_ENV not in os.environ
            and recorded
            == [(sys.executable, [sys.executable, "-m", "akaribot.core.entrypoints.run", "--adapter", "web"])]
        )
    finally:
        run_module._lock_file = original_lock
        if original_readonly is None:
            os.environ.pop(run_module.CONFIG_READONLY_ENV, None)
        else:
            os.environ[run_module.CONFIG_READONLY_ENV] = original_readonly


@func_case
async def test_jobqueue_daemon(tester: Tester):
    await tester.test(_test_embedded_hub_starts_before_peers, "内置 WebSocket Hub 先于 Peer 启动")
    await tester.test(_test_external_and_database_backends_skip_hub, "外部 Hub 与数据库后端不启动内置 Hub")
    await tester.test(_test_embedded_hub_start_failure_rolls_back, "内置 WebSocket Hub 启动失败回滚")
    await tester.test(
        _test_invalid_websocket_mode_fails_before_starting_processes, "非法 WebSocket Hub 模式在启动前失败"
    )
    await tester.test(_test_sqlite_database_backend_warns_without_changing_selection, "SQLite 数据库后端启动警告")
    await tester.test(_test_cleanup_keeps_hub_until_last, "守护进程按 Bot、Server、Hub 顺序关闭")
    await tester.test(
        _test_isolated_adapters_get_stop_event_and_server_timeout,
        "为独立适配器分配停止事件，且 Server 关闭超时大于 WebRender 关闭耗时",
    )
    await tester.test(
        _test_reexec_self_clears_readonly_closes_lock_and_invokes_execv,
        "守护进程原地重启时清除只读标记、释放锁文件并调用 execv",
    )
    await tester.test(_test_cancelled_daemon_cleans_children, "守护进程任务取消仍执行子进程清理")
    await tester.test(_test_windows_lock_record_skips_mandatory_lock_byte, "Windows 锁记录避开 mandatory 锁定字节")
    return tester


async def _test_cancelled_daemon_cleans_children():
    started = asyncio.Event()

    async def run():
        started.set()
        await asyncio.Event().wait()

    with (
        patch.object(daemon, "multiprocess_run_until_complete"),
        patch.object(daemon, "run_bot", side_effect=run),
        patch.object(daemon, "cleanup_processes") as cleanup,
    ):
        task = asyncio.create_task(daemon.main_async())
        await started.wait()
        task.cancel()
        result = await asyncio.gather(task, return_exceptions=True)
    return isinstance(result[0], asyncio.CancelledError) and cleanup.call_count == 1


def _test_windows_lock_record_skips_mandatory_lock_byte():
    from bot import _write_lock_record

    with tempfile.TemporaryDirectory(prefix="akari-windows-lock-") as temporary:
        path = Path(temporary) / ".bot.lock"
        with path.open("w+", encoding="utf-8") as handle:
            with patch.object(sys, "platform", "win32"):
                _write_lock_record(handle)
        raw = path.read_bytes()
    return raw.startswith(b"\n") and json.loads(raw[1:])["pid"] == os.getpid()
