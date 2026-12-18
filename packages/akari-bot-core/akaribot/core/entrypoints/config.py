"""配置读写入口。

供 CLI 以子进程调用，负责配置的读取、写入与安装后的补全。
JSON 结果输出至标准输出，日志与进度输出至标准错误，写入操作统一通过 ``CFGManager.edit_write()`` 的原子路径执行。
"""

from __future__ import annotations

import argparse
import importlib
import json
import math
import re
import sys
from collections.abc import Mapping
from typing import Any

PLACEHOLDER_PATTERN = re.compile(r"^<Replace me.*?>$")

# 标记 i18n 快照是否已关联，子进程仅在需要读取注释时初始化一次。
_LOCALE_READY = False

# 配置注释的键前缀，与配置模板写入阶段使用的 i18n 键一致（core/config/__init__.py 的注释生成路径）。
COMMENT_KEY = "config.comments.{table}.{key}"


class ConfigInputError(ValueError):
    def __init__(self, field: str, *, unknown: bool = False):
        self.field = field
        self.unknown = unknown
        super().__init__(field)


def _bootstrap() -> None:
    # 入口以子进程运行时，读取配置表前必须先加载 builtins 配置（包含版本迁移），重复调用具备幂等性。
    from akaribot.core.builtins.config.bootstrap import bootstrap_config

    bootstrap_config()


def _base_table(table: str) -> tuple[str, bool]:
    if table == "secret":
        return "config", True
    if table.endswith("_secret"):
        return table.removesuffix("_secret"), True
    return table, False


def _entry_for_dist(dist: str):
    from akaribot.core.registry import PackageRegistry

    PackageRegistry.discover()
    for entries in (PackageRegistry.modules(), PackageRegistry.adapters()):
        for entry in entries.values():
            if entry.dist_name == dist:
                return entry
    return None


def _table_document(table: str) -> dict[str, Any]:
    from akaribot.core.builtins.config import CFGManager

    base, _ = _base_table(table)
    document = CFGManager.document(base)
    if document is None:
        raise KeyError(table)
    return dict(document)


def _localized_comment(table: str, key: str, secret: bool) -> str | None:
    from akaribot.core.builtins.config import CFGManager
    from akaribot.core.i18n import Locale

    _connect_locale()
    locale_name = (CFGManager.document("config") or {}).get("default_locale") or "zh_cn"
    locale = Locale(locale_name)
    table, _ = _base_table(table)
    if table.startswith("bot_"):
        table = table.partition("-")[0]
    secret_table = "secret" if table == "config" else f"{table}_secret"
    candidates = [COMMENT_KEY.format(table=secret_table if secret else table, key=key)]
    candidates.append(COMMENT_KEY.format(table=table, key=key))
    # 各适配器的 enable 共用一条注释，与配置写入路径的键查找规则一致。
    if table.startswith("bot_") and key == "enable" and not secret:
        candidates.append(COMMENT_KEY.format(table="bot", key=key))
    for candidate in candidates:
        text = locale.t(candidate, locale_failed_prompt=False)
        # 缺失的键可能回退为键名，也可能回退为 `{I18N:键名}` 标记。
        if text not in (candidate, f"{{I18N:{candidate}}}"):
            return text
    return None


def _connect_locale() -> None:
    # 子进程未持有启动阶段的 i18n 快照，未关联快照时 `Locale.t` 会回退为键名或 `{I18N:...}` 标记。
    # 快照仅需初始化并关联一次。
    global _LOCALE_READY
    if _LOCALE_READY:
        return
    from akaribot.core.constants import lang_list
    from akaribot.core.i18n import build_locale_snapshot, collect_locale_paths, connect_locale_snapshot

    build_locale_snapshot(list(lang_list.keys()), collect_locale_paths(), "akari-bot")
    connect_locale_snapshot("akari-bot")
    _LOCALE_READY = True


def _table_values(table: str, document: Mapping[str, Any]) -> list[dict[str, Any]]:
    # 键清单以配置文件为准（模板在生成阶段已将声明字段全部写入磁盘）。占位符判定逻辑由 schema 与 placeholders 共用。
    table, only_secret = _base_table(table)
    plain = {} if only_secret else document.get(table) or {}
    secret_table = "secret" if table == "config" else f"{table}_secret"
    secret = document.get(secret_table) or {}
    values: list[dict[str, Any]] = []
    for key in sorted({*plain, *secret}):
        raw = secret[key] if key in secret else plain[key]
        value = raw.unwrap() if hasattr(raw, "unwrap") else raw
        values.append(
            {
                "key": key,
                "value": value,
                "secret": key in secret,
                "is_placeholder": bool(PLACEHOLDER_PATTERN.match(str(value))),
            }
        )
    return values


def _schema(table: str) -> list[dict]:
    # 类型与默认值优先使用模板声明，未声明的项使用配置文件中的类型。
    document = _table_document(table)
    declared = _declared_defaults(table)
    items: list[dict] = []
    for entry in _table_values(table, document):
        meta = declared.get(entry["key"], {})
        cfg_type = meta.get("type")
        items.append(
            {
                "key": entry["key"],
                "type": getattr(cfg_type, "__name__", None) or type(entry["value"]).__name__,
                "default": meta.get("default"),
                "secret": entry["secret"],
                "comment": _localized_comment(table, entry["key"], entry["secret"]),
                "value": entry["value"],
                "is_placeholder": entry["is_placeholder"],
            }
        )
    return items


def _read_table_file(table: str) -> Any:
    # 单张表损坏会阻断 `CFGManager.load()` 的整体加载，此处按表逐个读取并单独记录失败项。
    from tomlkit import parse as toml_parser

    from akaribot.core.paths import Paths

    with open(Paths.config / f"{table}.toml", "r", encoding="utf-8") as handle:
        return toml_parser(handle.read())


def _placeholder_report(tables: str | None) -> dict[str, Any]:
    from akaribot.core.paths import Paths

    if tables is None:
        requested = sorted(path.stem for path in Paths.config.glob("*.toml"))
    else:
        requested = [name.strip() for name in tables.split(",") if name.strip()]

    table_counts: dict[str, dict[str, int]] = {}
    failed: dict[str, str] = {}
    scanned: list[str] = []
    count = 0
    for table in dict.fromkeys(requested):
        # 表名仅用于拼接配置目录下的文件名。包含路径分隔符的名称一律拒绝，避免读取目录之外的文件。
        if "/" in table or "\\" in table:
            failed[table] = "表名含路径分隔符"
            continue
        try:
            document = _read_table_file(table)
        except (OSError, UnicodeDecodeError) as error:
            failed[table] = f"读取失败：{type(error).__name__}: {error}"
            continue
        except Exception as error:  # noqa: BLE001 - 解析异常类型取决于 tomlkit，逐表记录后继续。
            failed[table] = f"解析失败：{type(error).__name__}: {error}"
            continue
        values = _table_values(table, document)
        placeholder = sum(1 for item in values if item["is_placeholder"])
        table_counts[table] = {"placeholder": placeholder, "total": len(values)}
        scanned.append(table)
        count += placeholder
    return {"tables": table_counts, "count": count, "scanned": scanned, "failed": failed}


def _declared_defaults(table: str) -> dict[str, dict]:
    from akaribot.core.builtins.config import CFGManager
    from akaribot.core.registry import PackageRegistry

    base, only_secret = _base_table(table)
    result: dict[str, dict] = {}
    modules = ["akaribot.core.config.base"]
    for entry in PackageRegistry.all().values():
        declared_table = entry.manifest.config_table or f"{'bot' if entry.kind == 'adapter' else 'module'}_{entry.name}"
        if declared_table == base or (entry.kind == "adapter" and base.startswith(f"{declared_table}-")):
            if (entry.root / "config.py").is_file():
                modules.append(f"{entry.import_path}.config")
    previous_readonly = CFGManager.readonly
    CFGManager.readonly = True
    try:
        for module_name in modules:
            module = importlib.import_module(module_name)
            for obj in vars(module).values():
                fields = getattr(obj, "__config_fields__", None)
                if not isinstance(fields, dict):
                    continue
                for name, meta in fields.items():
                    if not isinstance(meta, dict):
                        continue
                    declared_table = meta.get("table_name") or "config"
                    if declared_table != base and not (
                        declared_table.startswith("bot_") and base.startswith(f"{declared_table}-")
                    ):
                        continue
                    if only_secret and not meta.get("secret"):
                        continue
                    result.setdefault(
                        name,
                        {
                            "default": meta.get("default"),
                            "type": meta.get("cfg_type"),
                            "secret": meta.get("secret"),
                            "table_name": meta.get("table_name"),
                        },
                    )
    finally:
        CFGManager.readonly = previous_readonly
    return result


def _coerce(table: str, key: str, value: str) -> Any:
    # 若不执行类型转换，会将 `enable` 这类布尔项写入为字符串。
    # 实例表名（`bot_telegram-alt`）按前缀匹配基础配置表（`bot_telegram`）的声明。
    meta = _declared_defaults(table).get(key, {})
    cfg_type = meta.get("type")
    if cfg_type is None:
        existing = {item["key"]: item["value"] for item in _table_values(table, _table_document(table))}
        if key not in existing:
            raise ConfigInputError(f"{table}.{key}", unknown=True)
        cfg_type = type(existing[key])
    if isinstance(cfg_type, tuple):
        choices = cfg_type
    else:
        choices = (cfg_type,)
    for choice in choices:
        try:
            return _coerce_type(choice, value)
        except (ValueError, TypeError):
            continue
    raise ConfigInputError(f"{table}.{key}")


def _coerce_type(cfg_type: type, value: str) -> Any:
    if cfg_type is bool:
        lowered = value.strip().lower()
        if lowered in ("true", "1", "yes", "on"):
            return True
        if lowered in ("false", "0", "no", "off"):
            return False
        raise ValueError("Expected a boolean")
    if cfg_type is int:
        return int(value)
    if cfg_type is float:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Expected a finite number")
        return number
    if cfg_type is list:
        if value.lstrip().startswith("["):
            parsed = json.loads(value)
            if not isinstance(parsed, list):
                raise ValueError("Expected an array")
            return parsed
        return [item.strip() for item in value.split(",") if item.strip()]
    if cfg_type is dict:
        parsed = json.loads(value)
        if not isinstance(parsed, dict):
            raise ValueError("Expected an object")
        return parsed
    return value


def _resolve_table(table: str) -> str:
    from akaribot.core.builtins.config import CFGManager

    base, secret = _base_table(table.lower())
    resolved = CFGManager._resolve_table(base, fallback=False)
    return ("secret" if resolved == "config" else f"{resolved}_secret") if secret else resolved


def main(argv: list[str] | None = None) -> int:
    """入口。

    :param argv: 命令行参数，默认使用 ``sys.argv[1:]``。
    :return: 进程退出码。
    """
    parser = argparse.ArgumentParser(
        prog="python -m akaribot.core.entrypoints.config",
        description="读取、写入与补全实例配置。",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    schema = sub.add_parser("schema", help="列出某表的全部配置项")
    schema.add_argument("--table", required=True)
    schema.add_argument("--json", action="store_true")

    get = sub.add_parser("get", help="读取单个配置项")
    get.add_argument("key")
    get.add_argument("--table", required=True)
    get.add_argument("--json", action="store_true")

    set_ = sub.add_parser("set", help="写入单个配置项")
    set_.add_argument("key")
    set_.add_argument("value")
    set_.add_argument("--table", required=True)
    set_.add_argument("--json", action="store_true")

    sync = sub.add_parser("sync", help="导入某包的配置模板并补全实例配置")
    sync.add_argument("--package", required=True)
    sync.add_argument("--json", action="store_true")

    placeholders = sub.add_parser("placeholders", help="统计各表的待填写占位符")
    placeholders.add_argument("--tables", help="逗号分隔的表名。默认统计配置目录下的全部表")
    placeholders.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)

    # placeholders 仅按文件统计，配置加载失败时仍需要报告损坏的表。其余命令均通过配置管理器处理。
    if args.command != "placeholders":
        _bootstrap()

    try:
        if args.command == "placeholders":
            report = _placeholder_report(args.tables)
            if args.json:
                json.dump(report, sys.stdout, ensure_ascii=False, default=str)
                sys.stdout.write("\n")
            else:
                for table, counts in report["tables"].items():
                    print(f"{table}\t{counts['placeholder']}/{counts['total']}")
                print(f"待填写 {report['count']} 项，统计 {len(report['scanned'])} 张表。")
                if report["failed"]:
                    detail = "、".join(f"{name}（{reason}）" for name, reason in report["failed"].items())
                    print(f"未统计 {len(report['failed'])} 张表：{detail}")
            return 0

        if args.command == "schema":
            items = _schema(_resolve_table(args.table))
            if args.json:
                json.dump(items, sys.stdout, ensure_ascii=False, default=str)
                sys.stdout.write("\n")
            else:
                for item in items:
                    flag = "secret" if item["secret"] else item["type"]
                    print(f"{item['key']}\t{flag}\t{item['comment'] or '-'}\t{item['value']!r}")
            return 0

        if args.command == "get":
            from akaribot.core.builtins.config import CFGManager

            table = _resolve_table(args.table)
            meta = _declared_defaults(table).get(args.key, {})
            value = CFGManager.get(
                args.key,
                secret=bool(meta.get("secret")),
                table_name=None if meta and meta.get("table_name") is None else table,
            )
            if args.json:
                json.dump({"key": args.key, "value": value}, sys.stdout, ensure_ascii=False, default=str)
                sys.stdout.write("\n")
            else:
                print(value)
            return 0

        if args.command == "set":
            from akaribot.core.builtins.config import CFGManager

            table = _resolve_table(args.table)
            value = _coerce(table, args.key, args.value)
            meta = _declared_defaults(table).get(args.key, {})
            CFGManager.edit_write(
                args.key,
                value,
                secret=bool(meta.get("secret")),
                table_name=None if meta and meta.get("table_name") is None else table,
            )
            if args.json:
                json.dump({"key": args.key, "value": value}, sys.stdout, ensure_ascii=False)
                sys.stdout.write("\n")
            return 0

        entry = _entry_for_dist(args.package)
        if entry is None:
            print(f"未安装分发包 {args.package!r}。", file=sys.stderr)
            return 2
        from akaribot.core.builtins.config import CFGManager

        # 连接多语言快照后导入模板，使新写入的配置项附带已翻译的注释。
        _connect_locale()
        if args.package == "akari-bot-core":
            importlib.import_module("akaribot.core.config.base")
            from akaribot.core.config.jobqueue import bootstrap_jobqueue_config

            bootstrap_jobqueue_config()
            CFGManager.repair_i18n_comments()
            CFGManager.save()
            CFGManager.load()
            table = "config"
        else:
            module_name = f"{entry.import_path}.config"
            try:
                importlib.import_module(module_name)
                # 补齐遗留多语言注释标记并保存后，再重新加载以读取模板直接写入磁盘的配置表。
                CFGManager.repair_i18n_comments()
                CFGManager.save()
                CFGManager.load()
            except ModuleNotFoundError as exc:
                # 包未提供模块配置模板时属于正常状态，例如无专属配置表的内置模块。
                if exc.name != module_name:
                    raise
                CFGManager.repair_i18n_comments()
                CFGManager.save()
                print(f"{args.package} 没有模块配置模板，无需补写。", file=sys.stderr)
                if args.json:
                    json.dump(
                        {"package": args.package, "table": None, "keys": 0, "placeholders": []},
                        sys.stdout,
                        ensure_ascii=False,
                    )
                    sys.stdout.write("\n")
                return 0
            table = entry.manifest.config_table
        items = _schema(table) if table else []
        placeholders = [item["key"] for item in items if item["is_placeholder"]]
        result = {"package": args.package, "table": table, "keys": len(items), "placeholders": placeholders}
        if args.json:
            json.dump(result, sys.stdout, ensure_ascii=False)
            sys.stdout.write("\n")
        else:
            print(f"{args.package}\t表 {table}\t共 {len(items)} 项\t占位 {len(placeholders)} 项")
            for key in placeholders:
                print(f"  待填写：{key}")
        return 0
    except ConfigInputError as exc:
        from akaribot.core.builtins.config import CFGManager
        from akaribot.core.i18n import Locale

        _connect_locale()
        locale = Locale((CFGManager.document("config") or {}).get("default_locale") or "zh_cn")
        message_key = "config.error.unknown_field" if exc.unknown else "config.error.invalid_value"
        print(locale.t(message_key, field=exc.field), file=sys.stderr)
        return 2
    except KeyError as exc:
        print(f"配置表不存在：{exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - 入口层捕获全部异常，错误信息面向调用方展示。
        print(f"配置操作失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
