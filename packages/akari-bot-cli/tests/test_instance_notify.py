"""CLI 包变更通知的结果解析与卸载顺序测试。

``Instance.notify_package_change`` 仅解析 core 入口返回的 JSON，用例将子进程结果替换为固定的 ``CompletedProcess``。
测试离线覆盖未运行、投递失败、实例拒绝与超时等分支，并验证卸载阻塞判定以及热卸载未确认时不执行 uv uninstall。
"""

import contextlib
import io
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import typer

from akaribot.cli import i18n
from akaribot.cli import venv as engine
from akaribot.cli.commands import module as module_command
from akaribot.cli.instance import CliError, Instance, _parse_notify_payload
from akaribot.testing import Tester, func_case

DIST = "akari-bot-module-dice"


def _use_cli_locale() -> None:
    # 测试框架在每个用例前重新运行 `load_modules()`，将当前快照关联至 core 命名空间。
    # CLI 的 `Locale` 按当前快照读取文案键，因此此处需要切换回 CLI 命名空间。
    i18n.build_locale_snapshot(list(i18n.SUPPORTED_LOCALES), [i18n.locales_dir()], "akaribot-cli")
    i18n.connect_locale_snapshot("akaribot-cli")


def _make_instance(root: Path) -> Instance:
    (root / "akaribot.toml").write_text("", encoding="utf-8")
    return Instance(root)


def _stub_result(instance: Instance, payload: dict | None, *, returncode: int, stderr: str = "") -> None:
    stdout = "" if payload is None else json.dumps(payload, ensure_ascii=False) + "\n"

    def run_core_capture(entrypoint: str, *args: str, timeout: float | None = 120.0, **env: str):
        return subprocess.CompletedProcess([entrypoint, *args], returncode, stdout, stderr)

    instance.is_running = lambda: True
    instance.run_core_capture = run_core_capture


def _notify(instance: Instance, payload: dict | None, *, returncode: int, stderr: str = ""):
    _stub_result(instance, payload, returncode=returncode, stderr=stderr)
    return instance.notify_package_change("install", DIST)


async def _test_delivered_confirms_and_unblocks():
    with TemporaryDirectory(prefix="akari-cli-notify-") as directory:
        instance = _make_instance(Path(directory))
        result = _notify(
            instance,
            {"ok": True, "status": "delivered", "remote": "server.post_package_install", "result": True, "detail": ""},
            returncode=0,
        )
    return (
        result.attempted
        and result.delivered
        and result.status == "delivered"
        and not result.blocks_uninstall
        and result.detail
        == i18n.t("cli.instance.notify_delivered", operation=i18n.t("cli.instance.notify_action_install"))
    )


async def _test_rejected_surfaces_reason_and_blocks():
    with TemporaryDirectory(prefix="akari-cli-notify-") as directory:
        instance = _make_instance(Path(directory))
        result = _notify(
            instance,
            {
                "ok": False,
                "status": "rejected",
                "remote": "server.post_package_remove",
                "result": False,
                "detail": "包未注册，或另有热重载正在进行。",
            },
            returncode=4,
        )
    # 仅检查 returncode 会丢失“实例拒绝”状态及 core 返回的具体原因。
    return (
        result.attempted
        and not result.delivered
        and result.status == "rejected"
        and result.blocks_uninstall
        and "包未注册" in result.detail
    )


async def _test_remote_not_running_blocks_uninstall():
    with TemporaryDirectory(prefix="akari-cli-notify-") as directory:
        instance = _make_instance(Path(directory))
        result = _notify(
            instance,
            {
                "ok": False,
                "status": "not_running",
                "remote": "server.post_package_remove",
                "result": None,
                "detail": "实例未运行：JobQueue 注册表里没有在线的 Server 实例",
            },
            returncode=3,
        )
    return result.status == "not_running" and result.blocks_uninstall and "没有在线的 Server" in result.detail


async def _test_timeout_is_not_silently_ok():
    with TemporaryDirectory(prefix="akari-cli-notify-") as directory:
        instance = _make_instance(Path(directory))
        result = _notify(
            instance,
            {
                "ok": False,
                "status": "timeout",
                "remote": "server.post_package_remove",
                "result": None,
                "detail": "已投递，但 300 秒内未收到实例确认",
            },
            returncode=5,
        )
    return result.status == "timeout" and result.blocks_uninstall and "结果未知" in result.detail


async def _test_missing_entrypoint_keeps_reason():
    with TemporaryDirectory(prefix="akari-cli-notify-") as directory:
        instance = _make_instance(Path(directory))
        result = _notify(
            instance,
            None,
            returncode=1,
            stderr="No module named 'akaribot.core.entrypoints.rpc'\n",
        )
    return (
        result.attempted
        and not result.delivered
        and result.status == "error"
        and result.blocks_uninstall
        and result.detail
        == i18n.t(
            "cli.instance.failure_core_entrypoint",
            prefix=i18n.t("cli.instance.notify_failed", operation=i18n.t("cli.instance.notify_action_install")),
        )
    )


async def _test_instance_not_running_does_not_block():
    with TemporaryDirectory(prefix="akari-cli-notify-") as directory:
        instance = _make_instance(Path(directory))
        instance.is_running = lambda: False
        result = instance.notify_package_change("remove", DIST)
    # 实例确实未运行时无待卸载的对象，卸载流程必须继续执行，避免受内部保护条件阻碍。
    return not result.attempted and not result.delivered and result.status == "" and not result.blocks_uninstall


async def _test_unknown_action_raises():
    with TemporaryDirectory(prefix="akari-cli-notify-") as directory:
        instance = _make_instance(Path(directory))
        try:
            instance.notify_package_change("frobnicate", DIST)
        except CliError:
            return True
        return False


async def _test_payload_parser_tolerates_noise():
    noisy = "warning: something\n" + json.dumps({"status": "delivered", "detail": "ok"}) + "\n"
    return (
        _parse_notify_payload(noisy) == {"status": "delivered", "detail": "ok"}
        and _parse_notify_payload("") is None
        and _parse_notify_payload("not json at all") is None
        and _parse_notify_payload('{"no_status": 1}') is None
    )


class _RecordingRunner:
    calls: list[list[str]]
    streamed: list[bool]

    def __init__(self, dry_run: bool = False, verbose: bool = False) -> None:
        self.calls = []
        self.streamed = []

    def run(self, argv: Any, *, env: Any = None) -> subprocess.CompletedProcess[str]:
        self.calls.append(list(argv))
        return subprocess.CompletedProcess(list(argv), 0, "", "")

    def run_streaming(self, argv: Any, *, env: Any = None) -> subprocess.CompletedProcess[str]:
        return self.run(argv, env=env)

    def run_checked(self, argv: Any, *, what: str, env: Any = None, stream: bool = False) -> None:
        # run_streaming 仅控制输出传输方式，因此仅在此处记录 1 次。
        self.streamed.append(stream)
        (self.run_streaming if stream else self.run)(argv, env=env)


def _registry_payload(kind: str = "module") -> dict:
    return {
        "packages": [
            {
                "dist": DIST,
                "name": "dice",
                "kind": kind,
                "version": "0.1.0",
                "import_path": "akaribot.modules.dice",
                "provides_modules": ["dice"],
            }
        ]
    }


def _remove_with_notify(notify: dict, returncode: int) -> tuple[int | None, list[list[str]], list[bool], str]:
    runner = _RecordingRunner()
    previous_runner = engine.CommandRunner
    previous_resolver = module_command.require_instance
    engine.CommandRunner = lambda **kwargs: runner  # type: ignore[assignment]
    out, err = io.StringIO(), io.StringIO()
    code: int | None = None
    try:
        with TemporaryDirectory(prefix="akari-cli-remove-") as directory:
            root = Path(directory)
            instance = _make_instance(root)
            # 模拟运行中实例，仅返回注册表查询与热卸载通知结果。
            instance.is_running = lambda: True
            instance.run_core_capture = lambda entrypoint, *args, timeout=120.0, **env: subprocess.CompletedProcess(
                [entrypoint, *args],
                0 if entrypoint == "registry" else returncode,
                json.dumps(_registry_payload()) + "\n" if entrypoint == "registry" else json.dumps(notify) + "\n",
                "",
            )
            module_command.require_instance = lambda *args, **kwargs: instance
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    module_command.remove(DIST, instance=root)
                except typer.Exit as exc:
                    code = exc.exit_code
    finally:
        engine.CommandRunner = previous_runner  # type: ignore[assignment]
        module_command.require_instance = previous_resolver  # type: ignore[assignment]
    return code, runner.calls, runner.streamed, out.getvalue() + err.getvalue()


async def _test_remove_aborts_before_uninstall_when_detach_unconfirmed():
    code, calls, _, text = _remove_with_notify(
        {
            "ok": False,
            "status": "rejected",
            "remote": "server.post_package_remove",
            "result": False,
            "detail": "包未注册，或另有热重载正在进行。",
        },
        4,
    )
    return code == 1 and calls == [] and DIST in text and "包未注册" in text


async def _test_remove_uninstalls_after_confirmed_detach():
    code, calls, streamed, _ = _remove_with_notify(
        {"ok": True, "status": "delivered", "remote": "server.post_package_remove", "result": True, "detail": ""},
        0,
    )
    # 卸载过程可能耗时数分钟，必须启用实时转发，避免界面在执行期间无输出反馈。
    return code is None and len(calls) == 1 and DIST in calls[0] and "uninstall" in calls[0] and streamed == [True]


class _Catalog:
    def latest(self, dist: str) -> str:
        return "0.2.0"


def _update_with_notify(
    detach: tuple[dict, int], install: tuple[dict, int], *, kind: str = "module", defer_runtime: bool = False
) -> tuple[list[str], dict, list[list[str]]]:
    runner = _RecordingRunner()
    remotes: list[str] = []
    previous = (
        engine.CommandRunner,
        engine.config_sync,
        engine.db_upgrade,
        module_command.require_instance,
        module_command._load_catalog,
    )
    engine.CommandRunner = lambda **kwargs: runner  # type: ignore[assignment]
    engine.config_sync = lambda *args, **kwargs: None  # type: ignore[assignment]

    def migrate(*args, **kwargs):
        if defer_runtime:
            raise AssertionError("Deferred updates must migrate after the running server stops.")

    engine.db_upgrade = migrate  # type: ignore[assignment]
    module_command._load_catalog = lambda *args, **kwargs: _Catalog()  # type: ignore[assignment]
    out, err = io.StringIO(), io.StringIO()
    try:
        with TemporaryDirectory(prefix="akari-cli-update-") as directory:
            root = Path(directory)
            instance = _make_instance(root)
            instance.is_running = lambda: True

            def run_core_capture(entrypoint: str, *args: str, timeout: float | None = 120.0, **env: str):
                if entrypoint == "registry":
                    return subprocess.CompletedProcess(
                        [entrypoint, *args], 0, json.dumps(_registry_payload(kind)) + "\n", ""
                    )
                remotes.append(args[0])
                payload, returncode = detach if args[0].endswith("post_package_remove") else install
                return subprocess.CompletedProcess([entrypoint, *args], returncode, json.dumps(payload) + "\n", "")

            instance.run_core_capture = run_core_capture
            module_command.require_instance = lambda *args, **kwargs: instance
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                _, payload = module_command._perform_update(
                    None,
                    [DIST],
                    all_packages=False,
                    offline=False,
                    force=False,
                    assume_yes=True,
                    dry_run=False,
                    verbose=False,
                    json_mode=False,
                    defer_runtime=defer_runtime,
                )
    finally:
        (
            engine.CommandRunner,
            engine.config_sync,
            engine.db_upgrade,
            module_command.require_instance,
            module_command._load_catalog,
        ) = previous
    return remotes, payload, runner.calls


def _notify_payload(status: str, remote: str) -> tuple[dict, int]:
    codes = {"delivered": 0, "rejected": 4, "not_running": 3, "timeout": 5}
    return (
        {
            "ok": status == "delivered",
            "status": status,
            "remote": remote,
            "result": status == "delivered",
            "detail": "实例拒绝本次变更：包未注册，或另有热重载正在进行。" if status == "rejected" else "",
        },
        codes[status],
    )


async def _test_update_detaches_before_reloading():
    remotes, payload, argv = _update_with_notify(
        _notify_payload("delivered", "server.post_package_remove"),
        _notify_payload("delivered", "server.post_package_install"),
    )
    # 先热卸载旧版本再触发热加载，否则服务端会以“包已注册”为由拒绝更新。
    return (
        remotes == ["server.post_package_remove", "server.post_package_install"]
        and payload["updated"] == [DIST]
        and payload["restart_required"] is False
        and argv
    )


async def _test_update_skips_reload_when_detach_unconfirmed():
    remotes, payload, _ = _update_with_notify(
        _notify_payload("rejected", "server.post_package_remove"),
        _notify_payload("delivered", "server.post_package_install"),
    )
    # 旧版本未卸载成功时无需再次触发热加载（必定被拒绝），但需要将“需要重启”如实写入结果。
    return (
        remotes == ["server.post_package_remove"]
        and payload["updated"] == [DIST]
        and payload["reload_pending"] == [DIST]
        and payload["restart_required"] is True
    )


async def _test_update_does_not_detach_adapters():
    remotes, payload, _ = _update_with_notify(
        _notify_payload("delivered", "server.post_package_remove"),
        _notify_payload("delivered", "server.post_package_install"),
        kind="adapter",
    )
    # 适配器更新跳过热卸载阶段，仅在安装后发送热加载通知。
    return remotes == ["server.post_package_install"] and payload["restart_required"] is False


async def _test_deferred_update_does_not_wait_for_runtime():
    remotes, payload, argv = _update_with_notify(
        _notify_payload("delivered", "server.post_package_remove"),
        _notify_payload("delivered", "server.post_package_install"),
        defer_runtime=True,
    )
    return (
        remotes == []
        and bool(argv)
        and payload["updated"] == [DIST]
        and payload["reload_pending"] == [DIST]
        and payload["restart_required"] is True
    )


@func_case
async def test_cli_notify(tester: Tester):
    """cli.instance 包变更通知的结果解析与卸载顺序测试"""
    _use_cli_locale()
    await tester.test(_test_delivered_confirms_and_unblocks, "实例确认后视为已送达，不阻塞卸载")
    await tester.test(_test_rejected_surfaces_reason_and_blocks, "实例拒绝时保留原因并阻塞卸载")
    await tester.test(_test_remote_not_running_blocks_uninstall, "实例运行中但 Server 未在线时阻塞卸载")
    await tester.test(_test_timeout_is_not_silently_ok, "超时按结果未知处理并阻塞卸载")
    await tester.test(_test_missing_entrypoint_keeps_reason, "入口缺失时保留实际原因，安装操作仅输出告警")
    await tester.test(_test_instance_not_running_does_not_block, "实例未运行时不阻塞卸载")
    await tester.test(_test_unknown_action_raises, "未知操作类型直接抛出异常")
    await tester.test(_test_payload_parser_tolerates_noise, "结果解析容忍 stdout 噪声")
    await tester.test(
        _test_remove_aborts_before_uninstall_when_detach_unconfirmed, "热卸载未确认时中止执行 uv uninstall"
    )
    await tester.test(_test_remove_uninstalls_after_confirmed_detach, "热卸载确认后执行 uv uninstall")
    await tester.test(_test_update_detaches_before_reloading, "更新先热卸载旧版本再热加载新版本")
    await tester.test(_test_update_skips_reload_when_detach_unconfirmed, "热卸载未确认时跳过热加载并标记需要重启")
    await tester.test(_test_update_does_not_detach_adapters, "适配器更新跳过热卸载通知")
    await tester.test(_test_deferred_update_does_not_wait_for_runtime, "延迟运行时更新仅安装同步并标记需要重启")
    return tester
