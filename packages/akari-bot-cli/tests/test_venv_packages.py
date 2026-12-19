"""``akaribot venv add/remove/status`` 测试，覆盖环境中的全部包与清单记录的运行库。

这组命令是对 uv 的轻量封装，``add`` 与 ``remove`` 用于安装与卸载运行库。
``--save`` 控制是否记录至 ``akaribot.toml`` 的 ``runtime.requirements``，用例注入模拟对象以离线验证命令参数、清单写入与 JSON 结构。
"""

import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from rich.console import Console
from typer.testing import CliRunner

from akaribot.cli import i18n
from akaribot.cli import venv as engine
from akaribot.cli.commands import venv as venv_command
from akaribot.cli.instance import InstanceMeta
from akaribot.testing import Tester, func_case


def _use_cli_locale() -> None:
    i18n.build_locale_snapshot(list(i18n.SUPPORTED_LOCALES), [i18n.locales_dir()], "akaribot-cli")
    i18n.connect_locale_snapshot("akaribot-cli")


# 仅记录 uv 调用并跳过实际执行。dry_run 与 verbose 与真实执行器同名，由命令层原样传入。
class _FakeRunner:
    # 命令层自行构造执行器，因此按构造顺序保留引用，供用例读取实际命令参数。
    created: list["_FakeRunner"] = []

    def __init__(self, *, dry_run: bool = False, verbose: bool = False) -> None:
        self.dry_run = dry_run
        self.verbose = verbose
        self.calls: list[list[str]] = []
        _FakeRunner.created.append(self)

    def run_checked(self, argv, *, what, env=None, stream=False) -> None:
        self.calls.append([str(item) for item in argv])


def _instance(tmp: Path, *, requirements: tuple[str, ...] = ()):
    root = tmp / "instance"
    (root / engine.venv_python_path(Path(".venv")).parent).mkdir(parents=True, exist_ok=True)
    instance = engine.Instance.detached(root, venv=".venv")
    if requirements:
        instance.meta.set_requirements(list(requirements))
    instance.meta.save()
    # 解释器存在与否仅影响状态检查，写入占位文件即可。
    engine.venv_python_path(root / ".venv").write_text("", encoding="utf-8")
    return instance


def _installed(*items: engine.InstalledDist) -> dict[str, engine.InstalledDist]:
    return {engine.canonical(item.dist): item for item in items}


def _invoke(instance, argv: list[str]):
    _FakeRunner.created.clear()
    buffer = io.StringIO()
    console = Console(file=buffer, width=200, force_terminal=False)
    with (
        patch.object(venv_command, "require_instance", return_value=instance),
        patch.object(venv_command, "console", console),
        patch.object(engine, "CommandRunner", _FakeRunner),
    ):
        result = CliRunner().invoke(venv_command.app, argv)
    runner = _FakeRunner.created[-1] if _FakeRunner.created else _FakeRunner()
    return result, runner, buffer.getvalue() or result.stdout


def _requirements(instance) -> tuple[str, ...]:
    return InstanceMeta.load(instance.root).requirements


def _test_status_json_lists_every_distribution():
    # 界面据此管理环境，一次获取所有已安装的包、属于 AkariBot 的包以及记录在清单中的项。
    with TemporaryDirectory(prefix="akari-venv-") as raw:
        instance = _instance(Path(raw), requirements=("httpx>=0.27",))
        found = _installed(
            engine.InstalledDist("akari-bot-core", "0.1.0"),
            engine.InstalledDist("httpx", "0.28.1", requires=("certifi",)),
            engine.InstalledDist("certifi", "2025.1.31"),
        )
        with patch.object(engine, "probe_environment", return_value=found):
            result, _runner, _text = _invoke(instance, ["status", "--json"])
        payload = json.loads(result.stdout)
    by_name = {item["dist"]: item for item in payload["installed"]}
    return (
        result.exit_code == 0
        and payload["requirements"] == ["httpx>=0.27"]
        and payload["installed_count"] == 3
        and payload["package_count"] == 1
        and payload["core_version"] == "0.1.0"
        and by_name["httpx"]["recorded"] is True
        and by_name["certifi"]["recorded"] is False
        and by_name["akari-bot-core"]["akari"] is True
        and by_name["httpx"]["akari"] is False
        and by_name["httpx"]["requires"] == ["certifi"]
    )


def _test_add_saves_pinned_spec():
    with TemporaryDirectory(prefix="akari-venv-") as raw:
        instance = _instance(Path(raw))
        with patch.object(
            engine, "probe_environment", return_value=_installed(engine.InstalledDist("httpx", "0.28.1"))
        ):
            result, runner, _text = _invoke(instance, ["add", "httpx"])
        recorded = _requirements(instance)
    return (
        result.exit_code == 0
        and recorded == ("httpx==0.28.1",)
        and any("install" in call and call[-1] == "httpx" for call in runner.calls)
    )


def _test_add_without_save_keeps_manifest():
    with TemporaryDirectory(prefix="akari-venv-") as raw:
        instance = _instance(Path(raw))
        with patch.object(
            engine, "probe_environment", return_value=_installed(engine.InstalledDist("httpx", "0.28.1"))
        ):
            result, runner, _text = _invoke(instance, ["add", "httpx", "--no-save"])
        recorded = _requirements(instance)
    return result.exit_code == 0 and recorded == () and runner.calls != []


def _test_add_dry_run_changes_nothing():
    with TemporaryDirectory(prefix="akari-venv-") as raw:
        instance = _instance(Path(raw))
        result, runner, _text = _invoke(instance, ["add", "httpx", "--dry-run"])
        recorded = _requirements(instance)
    # 试运行由执行器直接跳过，命令层仍构造执行器并传递命令参数，跳过磁盘与清单写入。
    return result.exit_code == 0 and recorded == () and runner.dry_run is True and runner.calls != []


def _test_add_repository_url_records_named_spec():
    # 直接粘贴仓库地址时补充 git+ 前缀，安装完成后按 direct_url 反向查找包名再记录。
    with TemporaryDirectory(prefix="akari-venv-") as raw:
        instance = _instance(Path(raw))
        found = _installed(engine.InstalledDist("requests", "2.32.3", url="git+https://github.com/psf/requests"))
        with patch.object(engine, "probe_environment", return_value=found):
            result, runner, _text = _invoke(instance, ["add", "https://github.com/psf/requests"])
        recorded = _requirements(instance)
    return (
        result.exit_code == 0
        and recorded == ("requests @ git+https://github.com/psf/requests",)
        and any(call[-1] == "git+https://github.com/psf/requests" for call in runner.calls)
    )


def _test_add_unresolvable_reference_warns_and_skips_record():
    with TemporaryDirectory(prefix="akari-venv-") as raw:
        instance = _instance(Path(raw))
        with patch.object(engine, "probe_environment", return_value=_installed()):
            result, _runner, _text = _invoke(instance, ["add", "git+https://example.invalid/repo"])
        recorded = _requirements(instance)
    # 警告通过 stderr 输出，CliRunner 会将标准输出与标准错误合并至 output 中。
    return result.exit_code == 0 and recorded == () and "git+https://example.invalid/repo" in result.output


def _test_remove_save_drops_record():
    with TemporaryDirectory(prefix="akari-venv-") as raw:
        instance = _instance(Path(raw), requirements=("httpx>=0.27",))
        with patch.object(
            engine, "probe_environment", return_value=_installed(engine.InstalledDist("httpx", "0.28.1"))
        ):
            result, runner, _text = _invoke(instance, ["remove", "httpx"])
        recorded = _requirements(instance)
    return (
        result.exit_code == 0
        and recorded == ()
        and any("uninstall" in call and call[-1] == "httpx" for call in runner.calls)
    )


def _test_remove_without_save_keeps_record():
    with TemporaryDirectory(prefix="akari-venv-") as raw:
        instance = _instance(Path(raw), requirements=("httpx>=0.27",))
        with patch.object(
            engine, "probe_environment", return_value=_installed(engine.InstalledDist("httpx", "0.28.1"))
        ):
            result, runner, _text = _invoke(instance, ["remove", "httpx", "--no-save"])
        recorded = _requirements(instance)
    return result.exit_code == 0 and recorded == ("httpx>=0.27",) and runner.calls != []


def _test_remove_record_without_install_only_drops_record():
    # 记录尚存但环境中已不存在该包时，虽然无包可卸载，但仍需要能够删除清单中的记录。
    with TemporaryDirectory(prefix="akari-venv-") as raw:
        instance = _instance(Path(raw), requirements=("httpx>=0.27",))
        with patch.object(engine, "probe_environment", return_value=_installed()):
            result, runner, _text = _invoke(instance, ["remove", "httpx"])
        recorded = _requirements(instance)
    return result.exit_code == 0 and recorded == () and runner.calls == []


def _test_remove_absent_fails():
    with TemporaryDirectory(prefix="akari-venv-") as raw:
        instance = _instance(Path(raw))
        with patch.object(engine, "probe_environment", return_value=_installed()):
            result, runner, _text = _invoke(instance, ["remove", "nosuchpkg"])
    return result.exit_code != 0 and runner.calls == []


def _test_recreate_reinstalls_recorded_requirements():
    # 清单中记录的运行库随环境重建一并补充安装。未记录时不额外调用 uv。
    with TemporaryDirectory(prefix="akari-venv-") as raw:
        root = Path(raw)
        instance = _instance(root, requirements=("httpx>=0.27", "git+https://github.com/psf/requests"))
        runner = _FakeRunner()
        installed = engine.install_runtime_requirements(instance, instance.python, runner=runner)
        empty_root = root / "empty"
        empty_root.mkdir()
        plain = _instance(empty_root)
        nothing = engine.install_runtime_requirements(plain, plain.python, runner=runner)
    return (
        installed == ("httpx>=0.27", "git+https://github.com/psf/requests")
        and len(runner.calls) == 1
        and "httpx>=0.27" in runner.calls[0]
        and nothing == ()
        and len(runner.calls) == 1
    )


def _test_probe_sees_distributions_without_entry_points():
    # 环境检查函数按包名前缀判定 AkariBot 包，资源包这类不包含入口点的包也必须被枚举到。
    found = engine.probe_environment(engine.system_python())
    return "akari-bot-core" in found and "akari-bot-html2text" in found


@func_case
async def test_venv_packages(tester: Tester):
    """cli.venv 环境包清单与运行库安装卸载测试"""
    _use_cli_locale()
    await tester.test(_test_status_json_lists_every_distribution, "status --json 列出全部包与记录标记")
    await tester.test(_test_add_saves_pinned_spec, "add 记录固定版本的依赖声明")
    await tester.test(_test_add_without_save_keeps_manifest, "指定 --no-save 时仅安装包并保持清单不变")
    await tester.test(_test_add_dry_run_changes_nothing, "试运行保持环境与清单不变")
    await tester.test(_test_add_repository_url_records_named_spec, "仓库地址补充 git+ 前缀并记录包名")
    await tester.test(_test_add_unresolvable_reference_warns_and_skips_record, "无法识别包名时仅安装并输出警告")
    await tester.test(_test_remove_save_drops_record, "remove 同时删除清单记录并卸载包")
    await tester.test(_test_remove_without_save_keeps_record, "指定 --no-save 时卸载包但保留清单记录")
    await tester.test(_test_remove_record_without_install_only_drops_record, "环境中未安装该包时仅删除清单记录")
    await tester.test(_test_remove_absent_fails, "未安装且未记录时返回非零退出码")
    await tester.test(_test_recreate_reinstalls_recorded_requirements, "环境重建按清单补充安装运行库")
    await tester.test(
        _test_probe_sees_distributions_without_entry_points, "环境检查按包名前缀识别无入口点的 AkariBot 包"
    )

    return tester
