"""多实例身份模型单元测试，覆盖以下 4 项核心行为：

- 身份生成：默认实例的 `client_name` 保持不变，命名实例的名称带有 `-<实例 ID>` 后缀。
- 配置的实例作用域：实例配置表存在时优先读取该表，传入 `_fallback=False` 时 `enable` 仅查询实例配置表，写入与删除仅作用于实例配置表。
- 守护进程的实例发现与前置冲突检查：孤立配置仅触发告警，端口或密钥冲突时中止启动。
- 四元组平台判断条件：`available_for="Telegram"` 覆盖全部 Telegram 实例，`_return_cache` 区分不同作用域参数的缓存结果。

守护进程与配置表的用例一律使用临时配置目录，退出时完整还原 `CFGManager` 与 `Info` 的类属性。
"""

import ast
import importlib
import shutil
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import bot as daemon
from akaribot.core.alive import Alive
from akaribot.core.builtins.config import CFGManager
from akaribot.core.constants import Info
from akaribot.core.loader import ModulesManager
from akaribot.core.registry import PackageEntry, PackageManifest, PackageRegistry
from akaribot.testing import Tester, func_case
from akaribot.core.types import Module
from akaribot.core.types.module.component_meta import CommandMeta, EventMeta

# 目录名映射为平台展示名称。`onebot` 与 `milky` 均为 `"QQ"`，因为二者对应同一批账号与场景数据的 2 种协议实现。
PLATFORM_NAMES = {
    "discord": "Discord",
    "kook": "KOOK",
    "matrix": "Matrix",
    "milky": "QQ",
    "onebot": "QQ",
    "qqbot": "QQBot",
    "telegram": "Telegram",
    "web": "Web",
}

BASE_CONFIG = 'default_locale = "zh_cn"\nconfig_version = 3\n[config]\n[secret]\n'

SCOPE_CONFIG_FILES = {
    "config.toml": BASE_CONFIG,
    "bot_telegram.toml": (
        '[bot_telegram]\nenable = true\ntelegram_api_url = "https://base.example"\n'
        '[bot_telegram_secret]\ntelegram_token = "base-token"\n'
    ),
    "bot_telegram-alt.toml": (
        '[bot_telegram-alt]\nenable = false\ntelegram_api_url = "https://alt.example"\n'
        '[bot_telegram-alt_secret]\ntelegram_token = "alt-token"\n'
    ),
    "bot_kook.toml": '[bot_kook]\nenable = true\n[bot_kook_secret]\nkook_token = "kook-token"\n',
}

DISCOVERY_CONFIG_FILES = {
    "config.toml": BASE_CONFIG,
    "bot_telegram.toml": "[bot_telegram]\nenable = true\n",
    "bot_telegram-alt.toml": "[bot_telegram-alt]\nenable = true\n",
    "bot_telegram-alt2.toml": "[bot_telegram-alt2]\nenable = false\n",
    "bot_telegram-bad-id.toml": "[bot_telegram-bad-id]\nenable = true\n",
    "bot_foo-alt.toml": "[bot_foo-alt]\nenable = true\n",
    "bot_kook.toml": "[bot_kook]\n",
}

CONFLICT_CONFIG_FILES = {
    "config.toml": BASE_CONFIG,
    "bot_telegram.toml": '[bot_telegram]\nenable = true\n[bot_telegram_secret]\ntelegram_token = "same-token"\n',
    "bot_telegram-alt.toml": (
        '[bot_telegram-alt]\nenable = true\n[bot_telegram-alt_secret]\ntelegram_token = "same-token"\n'
    ),
    "bot_web.toml": '[bot_web]\nenable = true\nweb_host = "127.0.0.1"\nweb_port = 6485\n',
    "bot_web-alt.toml": '[bot_web-alt]\nenable = true\nweb_host = "127.0.0.1"\nweb_port = 6485\n',
    "bot_onebot.toml": '[bot_onebot]\nenable = true\nqq_host = "127.0.0.1:8080"\n',
    "bot_onebot-alt.toml": '[bot_onebot-alt]\nenable = true\nqq_host = "0.0.0.0:8080"\n',
    "bot_milky.toml": '[bot_milky]\nenable = true\nqq_host = "http://milky.example.com:8080"\n',
}


@contextmanager
def _temp_config(files: dict[str, str]):
    original_path = CFGManager.config_path
    original_readonly = CFGManager.readonly
    original_instance_id = Info.instance_id

    tmp = Path(tempfile.mkdtemp(prefix="akari_multi_instance_"))
    try:
        for name, content in files.items():
            (tmp / name).write_text(content, encoding="utf-8")
        CFGManager.switch_config_path(tmp)
        CFGManager.readonly = False
        Info.instance_id = ""
        yield tmp
    finally:
        Info.instance_id = original_instance_id
        CFGManager.readonly = original_readonly
        CFGManager.switch_config_path(original_path)
        shutil.rmtree(tmp, ignore_errors=True)


@contextmanager
def _adapters_only(*names: str):
    real = PackageRegistry.adapters()
    with patch.object(PackageRegistry, "adapters", return_value={name: real[name] for name in names}):
        yield


@contextmanager
def _temporary_module(module_name: str, **fields):
    module = Module.assign(module_name=module_name, alias=None, recommend_modules=None, developers=None, **fields)
    module._db_load = True
    ModulesManager.add_module(module, "test.py")
    ModulesManager.refresh()
    try:
        yield module
    finally:
        ModulesManager.modules.pop(module_name, None)
        ModulesManager.modules_origin.pop(module_name, None)
        ModulesManager.refresh()


def _test_default_instance_names_are_byte_identical():
    saved = Info.instance_id
    try:
        Info.instance_id = ""
        for platform, expected in PLATFORM_NAMES.items():
            info = importlib.import_module(f"akaribot.adapters.{platform}.info")
            if info.platform_name != expected or info.client_name != expected:
                return False
            if Info.resolve_client_name(expected) != expected:
                return False
            if Info.resolve_client_name(expected, "") != expected:
                return False
            if not expected.startswith(info.target_prefix_list[0].split("|")[0]):
                return False
        # 明确传入参数生成实例名称，保持类属性不变。
        if Info.resolve_client_name("Telegram", "alt") != "Telegram-alt":
            return False
        if Info.resolve_client_name("QQBot", "alt") != "QQBot-alt":
            return False
        if Info.instance_id != "":
            return False
        Info.instance_id = "alt"
        return Info.resolve_client_name("Telegram") == "Telegram-alt"
    finally:
        Info.instance_id = saved


def _test_platform_identity_derivation():
    from akaribot.core.utils.platform_scope import resolve_platform_identity

    saved_platform_name = Info.platform_name
    try:
        Info.platform_name = "Telegram"
        if resolve_platform_identity("Telegram-alt|Group", "Telegram-alt") != ("Telegram", "Telegram|Group"):
            return False
        if resolve_platform_identity("Telegram|Group", "Telegram") != ("Telegram", "Telegram|Group"):
            return False
        # 前缀仅相差 1 个字符时，保持客户端段原样。
        if resolve_platform_identity("Telegram2|Group", "Telegram") != ("Telegram", "Telegram2|Group"):
            return False
        # 明确指定的 2 段优先于推导结果。
        if resolve_platform_identity("Telegram-alt|Group", "Telegram-alt", "Telegram", "Telegram|Group") != (
            "Telegram",
            "Telegram|Group",
        ):
            return False
        # 进程无法获取平台名称（例如 Server 或模拟环境）时改用 `client_name`。
        Info.platform_name = ""
        return resolve_platform_identity("Telegram-alt|Group", "Telegram-alt") == (
            "Telegram-alt",
            "Telegram-alt|Group",
        )
    finally:
        Info.platform_name = saved_platform_name


def _test_instance_config_scope():
    with _temp_config(SCOPE_CONFIG_FILES):
        base_url = CFGManager.get("telegram_api_url", table_name="bot_telegram")
        base_token = CFGManager.get("telegram_token", secret=True, table_name="bot_telegram")
        if base_url != "https://base.example" or base_token != "base-token":
            return False

        Info.instance_id = "alt"
        if CFGManager.get("telegram_api_url", table_name="bot_telegram") != "https://alt.example":
            return False
        if CFGManager.get("telegram_token", secret=True, table_name="bot_telegram") != "alt-token":
            return False
        if CFGManager.get("enable", table_name="bot_telegram") is not False:
            return False
        if not CFGManager.has("telegram_token", secret=True, table_name="bot_telegram"):
            return False

        # 实例配置表不存在时默认回退至基础配置表，传入 `_fallback=False` 时仅查询实例配置表。
        if CFGManager.get("kook_token", secret=True, table_name="bot_kook") != "kook-token":
            return False
        if CFGManager.get("enable", table_name="bot_kook", _fallback=False) is not None:
            return False
        if CFGManager.get("enable", table_name="bot_kook") is not True:
            return False

        # 实例作用域仅作用于适配器配置表，模块配置表与全局配置表保持原始表名。
        if CFGManager._resolve_table("module_dice") != "module_dice":
            return False
        if CFGManager._resolve_table("config") != "config":
            return False
        # 已指定实例配置表名时保持原始表名，避免重复拼接后缀。
        if CFGManager._resolve_table("bot_telegram-alt") != "bot_telegram-alt":
            return False

        # 写入与删除均仅作用于实例配置表。
        CFGManager.write("telegram_api_url", "https://written.example", str, False, "bot_telegram")
        Info.instance_id = ""
        if CFGManager.get("telegram_api_url", table_name="bot_telegram") != "https://base.example":
            return False
        Info.instance_id = "alt"
        if CFGManager.get("telegram_api_url", table_name="bot_telegram") != "https://written.example":
            return False
        if not CFGManager.delete("telegram_api_url", table_name="bot_telegram"):
            return False
        Info.instance_id = ""
        return CFGManager.get("telegram_api_url", table_name="bot_telegram") == "https://base.example"


def _test_discover_adapter_instances():
    with _temp_config(DISCOVERY_CONFIG_FILES), _adapters_only("telegram", "kook"):
        daemon.disabled_bots.clear()
        with patch.object(daemon.Logger, "warning") as warning:
            instances = daemon.discover_adapter_instances()
        discovered = [(item.platform, item.instance_id, item.client_name, item.table) for item in instances]
        if discovered != [
            ("telegram", "", "Telegram", "bot_telegram"),
            ("telegram", "alt", "Telegram-alt", "bot_telegram-alt"),
        ]:
            return False
        if sorted(daemon.disabled_bots) != ["kook", "telegram-alt2"]:
            return False
        messages = " ".join(str(call.args[0]) for call in warning.call_args_list)
        return (
            "foo-alt" in messages
            and "no adapter is installed" in messages
            and "bot_telegram-bad-id" in messages
            and "invalid instance id" in messages
            and "kook" in messages
        )


def _fake_adapter_entry(name: str, credential_fields: tuple[str, ...] = ()) -> PackageEntry:
    return PackageEntry(
        kind="adapter",
        name=name,
        dist_name="",
        version="0+local",
        import_path=f"akaribot.adapters.{name}",
        root=Path("akaribot/adapters") / name,
        manifest=PackageManifest(config_table=f"bot_{name}", credential_fields=credential_fields),
    )


def _run_conflict_check(instances) -> tuple[object, str]:
    with patch.object(daemon.Logger, "critical") as critical:
        try:
            daemon.check_instance_conflicts(instances)
            terminal = None
        except SystemExit as exc:
            terminal = exc
    return terminal, (critical.call_args.args[0] if critical.call_args else "")


def _instance(platform: str, instance_id: str = "", platform_name: str | None = None) -> daemon.AdapterInstance:
    table = f"bot_{platform}" + (f"-{instance_id}" if instance_id else "")
    return daemon.AdapterInstance(
        platform=platform,
        instance_id=instance_id,
        client_name=Info.resolve_client_name(platform_name or platform, instance_id),
        table=table,
    )


def _test_instance_conflict_checks():
    with _temp_config(CONFLICT_CONFIG_FILES), _adapters_only("telegram", "web", "onebot", "milky"):
        terminal, message = _run_conflict_check([_instance("web", platform_name="Web"), _instance("web", "alt", "Web")])
        if not isinstance(terminal, SystemExit) or terminal.code != 1:
            return False
        if "Web" not in message or "Web-alt" not in message or "6485" not in message:
            return False

        # 通配地址与具体地址争用同一端口。
        terminal, _ = _run_conflict_check([_instance("onebot", platform_name="QQ"), _instance("onebot", "alt", "QQ")])
        if not isinstance(terminal, SystemExit) or terminal.code != 1:
            return False

        # `milky` 的 `qq_host` 为远程服务地址，不同主机使用相同端口时允许共存。
        terminal, _ = _run_conflict_check(
            [_instance("onebot", platform_name="QQ"), _instance("milky", platform_name="QQ")]
        )
        if terminal is not None:
            return False

        telegram_entry = _fake_adapter_entry("telegram", ("telegram_token",))
        with patch.object(PackageRegistry, "adapters", return_value={"telegram": telegram_entry}):
            terminal, message = _run_conflict_check(
                [_instance("telegram", platform_name="Telegram"), _instance("telegram", "alt", "Telegram")]
            )
        if not isinstance(terminal, SystemExit) or terminal.code != 1:
            return False
        return "Telegram" in message and "Telegram-alt" in message and "telegram_token" in message


def _test_remote_milky_and_shared_gateway_token_are_allowed():
    files = {
        "config.toml": BASE_CONFIG,
        "bot_web.toml": '[bot_web]\nweb_host = "0.0.0.0"\nweb_port = 6485\n',
        "bot_milky.toml": '[bot_milky]\nqq_host = "http://10.42.0.9:6485"\n',
        "bot_onebot.toml": '[bot_onebot]\nqq_host = "127.0.0.1:6700"\n[bot_onebot_secret]\nqq_access_token = "shared"\n',
        "bot_onebot-alt.toml": '[bot_onebot-alt]\nqq_host = "127.0.0.1:6701"\n[bot_onebot-alt_secret]\nqq_access_token = "shared"\n',
    }
    with _temp_config(files), _adapters_only("web", "milky", "onebot"):
        remote, _ = _run_conflict_check([_instance("web", platform_name="Web"), _instance("milky", platform_name="QQ")])
        shared, _ = _run_conflict_check([_instance("onebot", platform_name="QQ"), _instance("onebot", "alt", "QQ")])
    return remote is None and shared is None


def _declared_bot_tables(source: str) -> set[str]:
    tables = set()
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        func = node.func
        func_name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
        if func_name != "on_bot_config":
            continue
        first = node.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            tables.add(f"bot_{first.value}")
    return tables


def _declared_field_names(source: str) -> set[str]:
    fields = set()
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.ClassDef):
            continue
        for statement in node.body:
            if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
                fields.add(statement.target.id)
    return fields


def _test_adapter_manifests_match_config_templates():
    adapters = PackageRegistry.adapters()
    if not adapters:
        return False
    for name, entry in adapters.items():
        # 适配器名称包含 `-` 会导致 `bot_<平台>-<实例>` 的拆分产生歧义。
        if "-" in name:
            return False
        config_source = (entry.root / "config.py").read_text(encoding="utf-8")
        if _declared_bot_tables(config_source) != {entry.manifest.config_table}:
            return False
        # 密钥字段必须声明于对应配置模板类中，否则冲突检查会遗漏该字段。
        if not set(entry.manifest.credential_fields) <= _declared_field_names(config_source):
            return False
    return True


def _test_four_way_scope_matches():
    from akaribot.core.loader import ModulesManager as manager

    with (
        _temporary_module("__test_mi_platform", available_for=["Telegram"]),
        _temporary_module("__test_mi_instance", available_for=["Telegram-alt"]),
        _temporary_module("__test_mi_excluded", available_for=["*"], exclude_from=["Telegram"]),
    ):
        base = manager.return_modules_list("Telegram|Group", "Telegram", "Telegram|Group", "Telegram")
        alt_scoped = manager.return_modules_list("Telegram-alt|Group", "Telegram-alt", "Telegram|Group", "Telegram")
        alt_legacy = manager.return_modules_list("Telegram-alt|Group", "Telegram-alt")

        if "__test_mi_platform" not in base or "__test_mi_platform" not in alt_scoped:
            return False
        # 缺少平台 2 段时仅检查前 2 项，平台级声明对该实例不生效，实例级声明仍然生效。
        if "__test_mi_platform" in alt_legacy or "__test_mi_instance" not in alt_legacy:
            return False
        if "__test_mi_instance" in base or "__test_mi_instance" not in alt_scoped:
            return False
        # `exclude_from` 的平台级声明同样覆盖实例。
        if "__test_mi_excluded" in base or "__test_mi_excluded" in alt_scoped:
            return False

        command = CommandMeta(function=lambda msg: None, command_template=[], available_for=["Telegram"])
        event = EventMeta(function=lambda msg: None, name="test.multi_instance", available_for=["Telegram"])
        if not command.available_for or command.exclude_from:
            return False
        from akaribot.core.types.module.component_matches import CommandMatches, EventMatches

        commands = CommandMatches.init()
        commands.add(command)
        events = EventMatches.init()
        events.add(event)
        return (
            bool(commands.get("Telegram-alt|Group", "Telegram-alt", "Telegram|Group", "Telegram"))
            and not commands.get("Telegram-alt|Group", "Telegram-alt")
            and bool(events.get("Telegram-alt|Group", "Telegram-alt", "Telegram|Group", "Telegram"))
            and not events.get("Telegram-alt|Group", "Telegram-alt")
        )


def _test_return_cache_does_not_collide():
    with _temporary_module("__test_mi_cache", available_for=["Telegram"]):
        scoped = ModulesManager.return_modules_list("Telegram-alt|Group", "Telegram-alt", "Telegram|Group", "Telegram")
        legacy = ModulesManager.return_modules_list("Telegram-alt|Group", "Telegram-alt")
        return "__test_mi_cache" in scoped and "__test_mi_cache" not in legacy


async def _test_session_info_platform_fields():
    from akaribot.core.builtins.session.info import SessionInfo

    saved_platform_name, saved_instance_id = Info.platform_name, Info.instance_id
    try:
        Info.platform_name = "Telegram"
        Info.instance_id = "alt"
        session = await SessionInfo.assign(
            target_id="Telegram-alt|Group|1",
            target_from="Telegram-alt|Group",
            client_name="Telegram-alt",
        )
        if (session.platform_name, session.platform_from) != ("Telegram", "Telegram|Group"):
            return False
        # 队列中的历史会话可能未包含平台 2 段，且 Server 进程未设置平台名称。
        session.platform_name = ""
        session.platform_from = ""
        Info.platform_name = ""
        await session.refresh_info()
        return (session.platform_name, session.platform_from) == ("Telegram-alt", "Telegram-alt|Group")
    finally:
        Info.platform_name = saved_platform_name
        Info.instance_id = saved_instance_id


def _test_alive_prefix_disambiguation():
    lease = datetime.now(UTC) + timedelta(seconds=300)
    Alive.refresh_peer("mi-p1", "Telegram", metadata={"target_prefix_list": ["Telegram|Group"]}, lease_until=lease)
    Alive.refresh_peer(
        "mi-p2", "Telegram-alt", metadata={"target_prefix_list": ["Telegram-alt|Group"]}, lease_until=lease
    )
    try:
        return (
            Alive.determine_client("Telegram|Group|1") == "Telegram"
            and Alive.determine_client("Telegram-alt|Group|1") == "Telegram-alt"
            and Alive.determine_target_from("Telegram-alt|Group|1") == "Telegram-alt|Group"
            and Alive.determine_target_from("Telegram|Group|1") == "Telegram|Group"
        )
    finally:
        Alive.values.pop("mi-p1", None)
        Alive.values.pop("mi-p2", None)


@func_case
async def test_multi_instance(tester: Tester):
    """多实例身份模型测试。"""
    await tester.test(_test_default_instance_names_are_byte_identical, "默认实例 client_name 与平台名称完全一致")
    await tester.test(_test_platform_identity_derivation, "平台 2 段的推导与回退")
    await tester.test(_test_instance_config_scope, "配置的实例作用域与 enable 禁用回退")
    await tester.test(_test_discover_adapter_instances, "实例发现与跳过孤立配置")
    await tester.test(_test_instance_conflict_checks, "端口与密钥冲突时中止启动")
    await tester.test(_test_remote_milky_and_shared_gateway_token_are_allowed, "远程 Milky 与共享网关令牌允许共存")
    await tester.test(_test_adapter_manifests_match_config_templates, "适配器清单与配置模板一致")
    await tester.test(_test_four_way_scope_matches, "四元组平台判断条件")
    await tester.test(_test_return_cache_does_not_collide, "return_modules_list 缓存键互相隔离")
    await tester.test(_test_session_info_platform_fields, "会话的平台 2 段填充与回退")
    await tester.test(_test_alive_prefix_disambiguation, "实例前缀优先于平台前缀匹配")
    return tester
