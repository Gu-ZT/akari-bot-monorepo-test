"""本机实例注册表与 ``akaribot instance`` 子命令测试。

注册表仅记录路径与策略（自动启动、崩溃重启、最后已知的期望状态），删除记录时保留实例目录。
在所有实例目录之外执行时，实例解析回退至注册表中的默认实例。
"""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from typer.testing import CliRunner

from akaribot.cli import i18n
from akaribot.cli.commands import instance as instance_cmd
from akaribot.cli.instance import resolve_instance_root
from akaribot.cli.instances import (
    InstanceRegistry,
    RegistryError,
    child_instances,
    probe_running,
    register_existing,
)
from akaribot.testing import Tester, func_case


def _use_cli_locale() -> None:
    i18n.build_locale_snapshot(list(i18n.SUPPORTED_LOCALES), [i18n.locales_dir()], "akaribot-cli")
    i18n.connect_locale_snapshot("akaribot-cli")


def _make_instance(root: Path, name: str = "demo") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "akaribot.toml").write_text(f'[instance]\nname = "{name}"\n', encoding="utf-8")
    return root


def _invoke(args, *, home: Path):
    with patch.dict(os.environ, {"AKARIBOT_HOME": str(home), "AKARI_INSTANCE_DIR": ""}):
        return CliRunner().invoke(instance_cmd.app, args)


async def _test_add_list_remove():
    with TemporaryDirectory(prefix="akari-reg-") as raw:
        base = Path(raw)
        home = base / "home"
        first = _make_instance(base / "one")
        second = _make_instance(base / "two")
        with patch.dict(os.environ, {"AKARIBOT_HOME": str(home)}):
            registry = InstanceRegistry()
            entry = registry.add(first, locale="zh_cn", autostart=True)
            registry.add(second)
            names = [item.name for item in registry.load()]
            listed = _invoke(["list", "--json"], home=home)
            payload = json.loads(listed.stdout)
            removed = registry.remove(entry.name)
            after = [item.name for item in registry.load()]
    return (
        names == ["one", "two"]
        and entry.autostart
        and removed
        and after == ["two"]
        and listed.exit_code == 0
        and len(payload) == 2
        and payload[0]["default"] is True
    )


async def _test_duplicate_root_keeps_existing_entry():
    # 同一目录重复记录时保留既有条目与策略。
    with TemporaryDirectory(prefix="akari-reg-") as raw:
        base = Path(raw)
        target = _make_instance(base / "one")
        with patch.dict(os.environ, {"AKARIBOT_HOME": str(base / "home")}):
            registry = InstanceRegistry()
            first = registry.add(target, autostart=True)
            second = registry.add(target, name="other")
            entries = registry.load()
    return first.name == second.name and len(entries) == 1 and entries[0].autostart


async def _test_add_rejects_non_instance():
    with TemporaryDirectory(prefix="akari-reg-") as raw:
        base = Path(raw)
        plain = base / "plain"
        plain.mkdir()
        with patch.dict(os.environ, {"AKARIBOT_HOME": str(base / "home")}):
            try:
                InstanceRegistry().add(plain)
            except RegistryError:
                rejected = True
            else:
                rejected = False
    return rejected


async def _test_add_parent_lists_child_instances():
    # 常出现误指定包含实例的上级目录的情况，抛出异常时应当提供可添加的子目录建议。
    with TemporaryDirectory(prefix="akari-reg-") as raw:
        base = Path(raw)
        project = base / "project"
        project.mkdir()
        _make_instance(project / "demo")
        with patch.dict(os.environ, {"AKARIBOT_HOME": str(base / "home")}):
            try:
                InstanceRegistry().add(project)
            except RegistryError as error:
                message = str(error)
            else:
                message = ""
            found = child_instances(project)
    return (
        str(project / "demo") in message
        and "akaribot.toml" in message
        and found == (project / "demo",)
        and child_instances(project / "demo") == ()
    )


async def _test_register_existing_is_idempotent():
    # 界面在实例目录中启动时自动记录，重复调用或指向非实例目录时直接返回 None 并跳过写入。
    with TemporaryDirectory(prefix="akari-reg-") as raw:
        base = Path(raw)
        home = base / "home"
        instance = _make_instance(base / "one")
        awkward = _make_instance(base / "My Bot")
        plain = base / "plain"
        plain.mkdir()
        with patch.dict(os.environ, {"AKARIBOT_HOME": str(home)}):
            first = register_existing(instance)
            again = register_existing(instance)
            skipped = register_existing(plain)
            named = register_existing(awkward)
            total = len(InstanceRegistry().load())
    return (
        first is not None
        and first.name == "one"
        and again is None
        and skipped is None
        and named is not None
        and named.name == "my-bot"
        and total == 2
    )


async def _test_register_existing_keeps_locale():
    with TemporaryDirectory(prefix="akari-reg-") as raw:
        base = Path(raw)
        instance = _make_instance(base / "one")
        (instance / "akaribot.toml").write_text('[instance]\nname = "one"\nlocale = "en_us"\n', encoding="utf-8")
        with patch.dict(os.environ, {"AKARIBOT_HOME": str(base / "home")}):
            entry = register_existing(instance)
    return entry is not None and entry.locale == "en_us"


async def _test_policy_and_default():
    with TemporaryDirectory(prefix="akari-reg-") as raw:
        base = Path(raw)
        home = base / "home"
        first = _make_instance(base / "one")
        second = _make_instance(base / "two")
        with patch.dict(os.environ, {"AKARIBOT_HOME": str(home)}):
            registry = InstanceRegistry()
            registry.add(first)
            second_entry = registry.add(second)
            registry.set_default(second_entry.name)
            updated = registry.update(second_entry.name, autostart=True, restart_on_crash=True)
            default = registry.default_name()
        return updated.autostart and updated.restart_on_crash and default == second_entry.name


async def _test_resolution_falls_back_to_default():
    # 在所有实例目录之外执行时，默认实例即为当前管理目标。
    with TemporaryDirectory(prefix="akari-reg-") as raw:
        base = Path(raw)
        home = base / "home"
        elsewhere = base / "elsewhere"
        elsewhere.mkdir()
        target = _make_instance(base / "one")
        with patch.dict(os.environ, {"AKARIBOT_HOME": str(home), "AKARI_INSTANCE_DIR": ""}):
            registry = InstanceRegistry()
            entry = registry.add(target)
            # add() 会将首个实例设为默认实例，此处核对解析结果。
            found = resolve_instance_root(elsewhere)
            registry.remove(entry.name)
            empty = resolve_instance_root(elsewhere)
    return found == target.resolve() and empty is None


async def _test_cli_add_use_policy_remove():
    with TemporaryDirectory(prefix="akari-reg-") as raw:
        base = Path(raw)
        home = base / "home"
        target = _make_instance(base / "one")
        added = _invoke(["add", str(target), "--name", "demo", "--locale", "zh_cn"], home=home)
        used = _invoke(["use", "demo"], home=home)
        policy = _invoke(["policy", "demo", "--autostart", "--restart-on-crash"], home=home)
        listed = _invoke(["list", "--json"], home=home)
        payload = json.loads(listed.stdout)
        removed = _invoke(["remove", "demo", "--yes"], home=home)
        missing = _invoke(["remove", "demo", "--yes"], home=home)
    return (
        added.exit_code == 0
        and used.exit_code == 0
        and policy.exit_code == 0
        and payload[0]["autostart"] is True
        and payload[0]["restart_on_crash"] is True
        and payload[0]["default"] is True
        and removed.exit_code == 0
        and missing.exit_code != 0
    )


async def _test_policy_requires_a_flag():
    with TemporaryDirectory(prefix="akari-reg-") as raw:
        base = Path(raw)
        home = base / "home"
        target = _make_instance(base / "one")
        _invoke(["add", str(target), "--name", "demo"], home=home)
        result = _invoke(["policy", "demo"], home=home)
    return result.exit_code != 0


async def _test_probe_running_reports_unknown_when_unreadable():
    # 探测失败时返回 None，确保清单中单个条目未知时整页仍正常展示。
    with TemporaryDirectory(prefix="akari-reg-") as raw:
        root = Path(raw) / "broken"
        root.mkdir()
        with patch("akaribot.cli.instance.Instance.is_running", side_effect=RuntimeError("boom")):
            outcome = probe_running(root)
    return outcome is None


@func_case
async def test_instance_registry(tester: Tester):
    """cli.instances 注册表与 instance 子命令测试"""
    _use_cli_locale()
    await tester.test(_test_add_list_remove, "添加、列出与移除")
    await tester.test(_test_duplicate_root_keeps_existing_entry, "同一目录重复添加时保留既有条目")
    await tester.test(_test_add_rejects_non_instance, "非实例目录拒绝添加")
    await tester.test(_test_add_parent_lists_child_instances, "添加父目录时列出可添加的子实例")
    await tester.test(_test_register_existing_is_idempotent, "自动添加具备幂等性，非实例与重复调用保持注册表不变")
    await tester.test(_test_register_existing_keeps_locale, "自动添加沿用实例自身的语言")
    await tester.test(_test_policy_and_default, "策略与默认实例写回注册表")
    await tester.test(_test_resolution_falls_back_to_default, "实例解析回退至默认实例")
    await tester.test(_test_cli_add_use_policy_remove, "instance 子命令添加、切换、设置策略与移除")
    await tester.test(_test_policy_requires_a_flag, "policy 未传入策略选项时返回非零退出码")
    await tester.test(_test_probe_running_reports_unknown_when_unreadable, "探测失败按未知处理")
    return tester
