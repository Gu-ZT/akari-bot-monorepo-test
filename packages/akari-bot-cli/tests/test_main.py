"""CLI 根命令的入口行为测试。

覆盖版本查询、无参数调用帮助、打包缺少元数据时的版本回退、子命令派发、交互引导与按需导入等入口行为。
用例通过 :class:`typer.testing.CliRunner` 在进程内直接调用根应用。
"""

import inspect
import json
import os
import subprocess
import sys
from importlib import metadata
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

import typer

from typer.testing import CliRunner

from akaribot.cli import __version__, i18n, main
from akaribot.cli.commands.init import init as init_command
from akaribot.testing import func_case, Tester

_MISSING_COMMAND = "Missing command"


class _FrozenMetadata:
    PackageNotFoundError = metadata.PackageNotFoundError

    @staticmethod
    def version(name: str) -> str:
        raise metadata.PackageNotFoundError(name)


class _UnreadableMetadata:
    @staticmethod
    def version(name: str) -> str:
        raise OSError(f"cannot read metadata for {name}")


def _use_cli_locale() -> None:
    # 框架连接的是 core 的 akari-bot 命名空间，获取 CLI 文案前需要关联该包的快照。
    i18n.build_locale_snapshot(list(i18n.SUPPORTED_LOCALES), [i18n.locales_dir()], "akaribot-cli")
    i18n.connect_locale_snapshot("akaribot-cli")


def _run(*args: str):
    return CliRunner().invoke(main.app, list(args))


async def _test_version_stdout_only_version():
    try:
        result = _run("--version")
        return (
            result.exit_code == 0
            and result.stdout.strip() == metadata.version(main.DIST_NAME)
            and _MISSING_COMMAND not in result.output
        )

    except Exception:
        return False


async def _test_version_matches_distribution_metadata():
    try:
        return main.version_string() == metadata.version(main.DIST_NAME)

    except Exception:
        return False


async def _test_bare_invocation_prints_help():
    try:
        result = _run()
        return (
            result.exit_code == main.NO_COMMAND_EXIT_CODE
            and "Usage:" in result.stdout
            and "Commands" in result.stdout
            and result.stderr == ""
            and _MISSING_COMMAND not in result.output
        )

    except Exception:
        return False


async def _test_version_and_help_first_wins():
    try:
        version_first = _run("--version", "--help")
        help_first = _run("--help", "--version")
        return (
            version_first.exit_code == 0
            and version_first.stdout.strip() == metadata.version(main.DIST_NAME)
            and help_first.exit_code == 0
            and "Usage:" in help_first.stdout
        )

    except Exception:
        return False


async def _test_version_falls_back_when_metadata_missing():
    try:
        with mock.patch.object(main, "metadata", _FrozenMetadata):
            missing = main.version_string()
            missing_run = _run("--version")
        with mock.patch.object(main, "metadata", _UnreadableMetadata):
            unreadable = main.version_string()
        return (
            missing == __version__
            and unreadable == __version__
            and missing_run.exit_code == 0
            and missing_run.stdout.strip() == __version__
        )

    except Exception:
        return False


async def _test_subcommand_still_dispatches():
    try:
        result = _run("new", "--help")
        return result.exit_code == 0 and "Usage:" in result.stdout and "akaribot new" in result.stdout

    except Exception:
        return False


async def _test_bare_invocation_enters_tui_on_terminal():
    # 可交互终端下无参数调用时直接进入界面，跳过帮助信息输出。
    calls: list[str] = []
    try:
        with (
            mock.patch.object(main, "_tui_available", return_value=True),
            mock.patch("akaribot.cli.instance.find_instance_root", return_value=Path("/tmp/inst")),
            mock.patch("akaribot.cli.commands.tui.run_interactive", side_effect=lambda **_: calls.append("tui")),
        ):
            result = _run()
        return result.exit_code == 0 and calls == ["tui"] and "Usage:" not in result.stdout
    except Exception:
        return False


async def _test_bare_invocation_guides_init_without_instance():
    # 若无实例则先询问，复用 init 逻辑完成初始化，再进入界面。
    calls: list[tuple] = []
    found = {"count": 0}

    def _find(*args, **kwargs):
        found["count"] += 1
        # 首次未检索到实例（触发引导流程），初始化后可成功检索。
        return None if found["count"] == 1 else Path("/tmp/inst")

    def _init(path, **kwargs):
        calls.append(("init", str(path), kwargs.get("locale")))

    try:
        with (
            mock.patch.object(main, "_tui_available", return_value=True),
            mock.patch("akaribot.cli.instance.find_instance_root", side_effect=_find),
            mock.patch("akaribot.cli.commands.init.init", side_effect=_init),
            mock.patch("akaribot.cli.commands.tui.run_interactive", side_effect=lambda **_: calls.append(("tui",))),
        ):
            result = CliRunner().invoke(main.app, ["--lang", "en_us"], input="y\n")
        return result.exit_code == 0 and calls == [("init", str(Path.cwd()), "en_us"), ("tui",)]
    except Exception:
        return False


async def _test_bare_invocation_aborts_when_init_declined():
    # 拒绝初始化时直接退出，跳过 init 与界面启动。
    calls: list[str] = []
    try:
        with (
            mock.patch.object(main, "_tui_available", return_value=True),
            mock.patch("akaribot.cli.instance.find_instance_root", return_value=None),
            mock.patch("akaribot.cli.commands.init.init", side_effect=lambda *a, **k: calls.append("init")),
            mock.patch("akaribot.cli.commands.tui.run_interactive", side_effect=lambda **_: calls.append("tui")),
        ):
            result = CliRunner().invoke(main.app, [], input="n\n")
        return result.exit_code != 0 and calls == []
    except Exception:
        return False


async def _test_init_is_callable_with_defaults():
    # `_ensure_instance` 仅传入路径与语言，因此 init 其余参数必须均有有效默认值。
    # 若参数设为必填或默认值变为 OptionInfo，无参数调用会失败而 `akaribot init` 仍可运行，该用例验证此差异。
    try:
        signature = inspect.signature(init_command)
        required = [
            name
            for name, parameter in signature.parameters.items()
            if name != "path" and parameter.default is inspect.Parameter.empty
        ]
        option_like = [
            name
            for name, parameter in signature.parameters.items()
            if isinstance(parameter.default, (typer.models.OptionInfo, typer.models.ArgumentInfo))
        ]
        return required == [] and option_like == []
    except Exception:
        return False


async def _test_tui_entry_registers_active_instance():
    # 在实例目录中进入界面时自动补充记录，本机清单与自动启动策略随后才有对象可供管理。
    from akaribot.cli.commands import tui as tui_cmd
    from akaribot.cli.instances import InstanceRegistry

    with TemporaryDirectory(prefix="akari-entry-") as raw:
        base = Path(raw)
        instance = base / "demo"
        instance.mkdir()
        (instance / "akaribot.toml").write_text('[instance]\nname = "demo"\nlocale = "zh_cn"\n', encoding="utf-8")
        plain = base / "plain"
        plain.mkdir()
        with mock.patch.dict(os.environ, {"AKARIBOT_HOME": str(base / "home"), "AKARI_INSTANCE_DIR": str(instance)}):
            first = tui_cmd.register_active()
            second = tui_cmd.register_active()
            entries = InstanceRegistry().load()
        with mock.patch.dict(os.environ, {"AKARIBOT_HOME": str(base / "home"), "AKARI_INSTANCE_DIR": str(plain)}):
            refused = tui_cmd.register_active()
    return (
        "demo" in first
        and str(instance.resolve()) in first
        and second == ""
        and refused == ""
        and [entry.name for entry in entries] == ["demo"]
        and entries[0].root == instance.resolve()
        and entries[0].locale == "zh_cn"
    )


async def _test_tui_entry_hands_the_note_to_the_ui():
    # 自动记录的结论由界面提示，否则无法获知注册表已被修改。
    from akaribot.cli.commands import tui as tui_cmd

    seen: list[str] = []

    class _Result:
        exit_code = 0

        def summary(self) -> str:
            return "done"

    def _run_tui(**kwargs):
        seen.append(str(kwargs.get("boot_note", "")))
        return _Result()

    with (
        mock.patch("akaribot.cli.invocation.is_interactive_terminal", return_value=True),
        mock.patch("akaribot.cli.tui.app.run_tui", side_effect=_run_tui),
        mock.patch.object(tui_cmd, "register_active", return_value="已自动添加 demo"),
    ):
        try:
            tui_cmd.run_interactive()
        except Exception as error:  # typer.Exit 属于正常退出。
            code = getattr(error, "exit_code", None)
            if code not in (0, None):
                return False
    return seen == ["已自动添加 demo"]


async def _test_tui_entry_adopts_the_only_child_instance():
    # 在仓库根目录这类存放实例的目录下，唯一的下级实例即为当前目标实例，自动记录并切换至该实例。
    from akaribot.cli.commands import tui as tui_cmd
    from akaribot.cli.tui import context

    with TemporaryDirectory(prefix="akari-discover-") as raw:
        base = Path(raw)
        project = base / "project"
        project.mkdir()
        solo = project / "only"
        solo.mkdir()
        (solo / "akaribot.toml").write_text('[instance]\nname = "only"\n', encoding="utf-8")
        home = base / "home"
        previous = context.active_root()
        try:
            with mock.patch.dict(os.environ, {"AKARIBOT_HOME": str(home), "AKARI_INSTANCE_DIR": ""}):
                context.set_active_root(None)
                with mock.patch("akaribot.cli.instance.Path.cwd", return_value=project):
                    single = tui_cmd.register_active()
                    switched = context.active_root()
                # 再次放入 1 个实例并更换为空注册表，下级存在 2 个实例时不自动选择，仅返回候选列表。
                second = project / "second"
                second.mkdir()
                (second / "akaribot.toml").write_text("[instance]\n", encoding="utf-8")
                context.set_active_root(None)
                with mock.patch.dict(os.environ, {"AKARIBOT_HOME": str(base / "home2"), "AKARI_INSTANCE_DIR": ""}):
                    with mock.patch("akaribot.cli.instance.Path.cwd", return_value=project):
                        ambiguous = tui_cmd.register_active()
                untouched = context.active_root()
        finally:
            context.set_active_root(previous)
    return (
        "only" in single
        and str(solo) in single
        and switched == solo.resolve()
        and str(solo) in ambiguous
        and str(second) in ambiguous
        and untouched is None
    )


async def _test_test_command_forwards_workers_option():
    from akaribot.cli.commands import test as test_cmd

    seen: list[tuple[str, tuple[str, ...]]] = []

    class _FakeTarget:
        def run_python_capture(self, *args, **kwargs):
            return type("_Proc", (), {"returncode": 0})()

        def run_module(self, module_name: str, *args: str, **env: str) -> int:
            seen.append((module_name, args))
            return 0

    try:
        with mock.patch.object(test_cmd, "require_instance", return_value=_FakeTarget()):
            short = _run("test", "-j", "4")
            long_auto = _run("test", "--workers", "auto")
        return (
            short.exit_code == 0
            and long_auto.exit_code == 0
            and seen == [("akaribot.testing", ("--workers", "4")), ("akaribot.testing", ("--workers", "auto"))]
        )
    except Exception:
        return False


async def _test_lazy_import_skips_heavy_modules():
    probe_main = (
        "import json, sys, akaribot.cli.main; "
        "heavy = [m for m in ('httpx', 'markdown_it', 'jinja2', 'watchdog', "
        "'akaribot.cli.docs_engine', 'akari_bot_i18n') if m in sys.modules]; "
        "cmds = [m for m in sys.modules if m.startswith('akaribot.cli.commands.')]; "
        "print(json.dumps({'heavy': heavy, 'cmds': cmds}))"
    )
    probe_store = (
        "import json, sys, akaribot.cli.adapter_store as s; "
        "before = 'akari_bot_i18n' in sys.modules; "
        "note = s.RENAME_NOTE; hint = s.NOT_AN_INSTANCE_HINT; "
        "print(json.dumps({'before': before, 'note': bool(note), 'hint': bool(hint), "
        "'same': note == s.rename_note() and hint == s.not_an_instance_hint()}))"
    )
    probe_venv = "import json, sys, akaribot.cli.venv; print(json.dumps({'httpx': 'httpx' in sys.modules}))"
    r_main = subprocess.run([sys.executable, "-c", probe_main], capture_output=True, text=True, check=False)
    r_store = subprocess.run([sys.executable, "-c", probe_store], capture_output=True, text=True, check=False)
    r_venv = subprocess.run([sys.executable, "-c", probe_venv], capture_output=True, text=True, check=False)
    if r_main.returncode != 0 or r_store.returncode != 0 or r_venv.returncode != 0:
        return False
    main_data = json.loads(r_main.stdout)
    store_data = json.loads(r_store.stdout)
    venv_data = json.loads(r_venv.stdout)
    return (
        main_data == {"heavy": [], "cmds": []}
        and store_data == {"before": False, "note": True, "hint": True, "same": True}
        and venv_data == {"httpx": False}
    )


async def _test_i18n_builds_only_active_and_fallback_locales():
    code = (
        "import json, akaribot.cli.i18n as mod; "
        "text = mod.t('cli.doctor.help'); "
        "print(json.dumps({'loaded': sorted(mod._loaded_locales), 'text': bool(text)}))"
    )
    with TemporaryDirectory(prefix="akari-i18n-") as raw:
        env_base = {**os.environ, "AKARI_I18N_CACHE_DIR": raw}
        zh = subprocess.run(
            [sys.executable, "-c", code],
            env={**env_base, "AKARIBOT_LANG": "zh_cn"},
            capture_output=True,
            text=True,
            check=False,
        )
        en = subprocess.run(
            [sys.executable, "-c", code],
            env={**env_base, "AKARIBOT_LANG": "en_us"},
            capture_output=True,
            text=True,
            check=False,
        )
    if zh.returncode != 0 or en.returncode != 0:
        return False
    zh_data = json.loads(zh.stdout)
    en_data = json.loads(en.stdout)
    return zh_data == {"loaded": ["zh_cn"], "text": True} and en_data == {"loaded": ["en_us", "zh_cn"], "text": True}


async def _test_config_sync_many_batches_and_falls_back():
    from akaribot.cli import venv as venv_engine
    from akaribot.cli.instance import CliError

    class _FakeInstance:
        def __init__(self, replies: list[SimpleNamespace]) -> None:
            self._replies = list(replies)
            self.calls: list[tuple[str, ...]] = []

        def run_core_capture(self, entrypoint: str, *args: str, **kwargs):
            self.calls.append((entrypoint, *args))
            return self._replies.pop(0)

    batched = _FakeInstance([SimpleNamespace(returncode=0, stdout='{"results": []}', stderr="")])
    venv_engine.config_sync_many(batched, ["akari-bot-core", "akari-bot-adapter-telegram", "akari-bot-core"])

    single = _FakeInstance([SimpleNamespace(returncode=0, stdout="ok", stderr="")])
    venv_engine.config_sync_many(single, ["akari-bot-core", "akari-bot-core"])

    fallback = _FakeInstance(
        [
            SimpleNamespace(returncode=2, stdout="", stderr="error: unrecognized arguments: --packages"),
            SimpleNamespace(returncode=0, stdout="ok", stderr=""),
            SimpleNamespace(returncode=0, stdout="ok", stderr=""),
        ]
    )
    venv_engine.config_sync_many(fallback, ["akari-bot-core", "akari-bot-adapter-telegram"])

    failing = _FakeInstance([SimpleNamespace(returncode=1, stdout="", stderr="boom")])
    raised = False
    try:
        venv_engine.config_sync_many(failing, ["akari-bot-core", "akari-bot-adapter-telegram"])
    except CliError:
        raised = True

    return (
        batched.calls == [("config", "sync", "--packages", "akari-bot-core", "akari-bot-adapter-telegram", "--json")]
        and single.calls == [("config", "sync", "--package", "akari-bot-core")]
        and fallback.calls
        == [
            ("config", "sync", "--packages", "akari-bot-core", "akari-bot-adapter-telegram", "--json"),
            ("config", "sync", "--package", "akari-bot-core"),
            ("config", "sync", "--package", "akari-bot-adapter-telegram"),
        ]
        and raised
    )


async def _test_docs_facts_reads_all_lazy_commands():
    from akaribot.cli.docs_engine.facts import collect_cli_commands, collect_cli_groups

    commands = collect_cli_commands()
    groups = collect_cli_groups(commands)
    return len(groups.get("*", [])) == len(main._LAZY_SUBCOMMANDS) and "doctor" in commands and "init" in commands


@func_case
async def test_cli_main(tester: Tester):
    """CLI 根命令的版本查询、无参数调用帮助、参数顺序与打包回退测试"""
    _use_cli_locale()
    # 实例解析使用注册表中的默认实例，因此整轮测试均指向空注册表，避免用例结果受运行环境既有记录影响。
    with TemporaryDirectory(prefix="akari-main-") as raw:
        with mock.patch.dict(os.environ, {"AKARIBOT_HOME": str(Path(raw) / "home"), "AKARI_INSTANCE_DIR": ""}):
            await _run_cli_main_cases(tester)
    return tester


async def _run_cli_main_cases(tester: Tester) -> None:
    await tester.test(_test_version_stdout_only_version, "指定 --version 时仅输出版本号并以退出码 0 退出")
    await tester.test(_test_version_matches_distribution_metadata, "版本号与包元数据一致")
    await tester.test(_test_bare_invocation_prints_help, "无参数调用输出帮助且不包含 Missing command")
    await tester.test(_test_version_and_help_first_wins, "同时指定 --version 与 --help 时以先出现的选项为准")
    await tester.test(_test_version_falls_back_when_metadata_missing, "用 Nuitka 打包后缺少元数据时回退至包内常量")
    await tester.test(_test_subcommand_still_dispatches, "子命令正常派发")
    await tester.test(_test_test_command_forwards_workers_option, "test 命令原样传递 -j 与 --workers 参数")
    await tester.test(_test_bare_invocation_enters_tui_on_terminal, "交互终端下无参数调用进入界面")
    await tester.test(_test_bare_invocation_guides_init_without_instance, "无实例时引导初始化")
    await tester.test(_test_bare_invocation_aborts_when_init_declined, "拒绝初始化时直接退出并跳过界面启动")
    await tester.test(_test_init_is_callable_with_defaults, "init 参数均有默认值可直接调用")
    await tester.test(_test_tui_entry_registers_active_instance, "进入界面时自动添加所在实例")
    await tester.test(_test_tui_entry_hands_the_note_to_the_ui, "自动添加结果交由界面提示")
    await tester.test(_test_tui_entry_adopts_the_only_child_instance, "自动发现并切换至唯一的下级实例")
    await tester.test(_test_lazy_import_skips_heavy_modules, "主模块与适配器存储按需导入重型依赖")
    await tester.test(_test_i18n_builds_only_active_and_fallback_locales, "本地化快照仅构建当前语言与回退语言")
    await tester.test(_test_config_sync_many_batches_and_falls_back, "config_sync_many 支持多包单次同步与回退")
    await tester.test(_test_docs_facts_reads_all_lazy_commands, "文档命令采集可遍历全部延迟注册子命令")
