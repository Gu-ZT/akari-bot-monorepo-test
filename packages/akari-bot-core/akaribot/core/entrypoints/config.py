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

from akaribot.core.i18n import t_core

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


def _cfg_manager():
    from akaribot.core.builtins.config import CFGManager

    return CFGManager


def _package_registry():
    from akaribot.core.registry import PackageRegistry

    return PackageRegistry


def _locale_cls():
    from akaribot.core.i18n import Locale

    return Locale


def _paths_cls():
    from akaribot.core.paths import Paths

    return Paths


def _base_table(table: str) -> tuple[str, bool]:
    if table == "secret":
        return "config", True
    if table.endswith("_secret"):
        return table.removesuffix("_secret"), True
    return table, False


def _entry_for_dist(dist: str):
    registry = _package_registry()
    registry.discover()
    for entries in (registry.modules(), registry.adapters()):
        for entry in entries.values():
            if entry.dist_name == dist:
                return entry
    return None


def _table_document(table: str) -> dict[str, Any]:
    base, _ = _base_table(table)
    document = _cfg_manager().document(base)
    if document is None:
        raise KeyError(table)
    return dict(document)


def _localized_comment(table: str, key: str, secret: bool) -> str | None:
    _connect_locale()
    locale_name = (_cfg_manager().document("config") or {}).get("default_locale") or "zh_cn"
    locale = _locale_cls()(locale_name)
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

    with open(_paths_cls().config / f"{table}.toml", "r", encoding="utf-8") as handle:
        return toml_parser(handle.read())


def _placeholder_report(tables: str | None) -> dict[str, Any]:
    if tables is None:
        requested = sorted(path.stem for path in _paths_cls().config.glob("*.toml"))
    else:
        requested = [name.strip() for name in tables.split(",") if name.strip()]

    table_counts: dict[str, dict[str, int]] = {}
    failed: dict[str, str] = {}
    scanned: list[str] = []
    count = 0
    for table in dict.fromkeys(requested):
        # 表名仅用于拼接配置目录下的文件名。包含路径分隔符的名称一律拒绝，避免读取目录之外的文件。
        if "/" in table or "\\" in table:
            failed[table] = t_core("entrypoint.config.error.table_separator")
            continue
        try:
            document = _read_table_file(table)
        except (OSError, UnicodeDecodeError) as error:
            failed[table] = t_core("entrypoint.config.error.read_failed", error_type=type(error).__name__, error=error)
            continue
        except Exception as error:  # noqa: BLE001 - 解析异常类型取决于 tomlkit，逐表记录后继续。
            failed[table] = t_core("entrypoint.config.error.parse_failed", error_type=type(error).__name__, error=error)
            continue
        values = _table_values(table, document)
        placeholder = sum(1 for item in values if item["is_placeholder"])
        table_counts[table] = {"placeholder": placeholder, "total": len(values)}
        scanned.append(table)
        count += placeholder
    return {"tables": table_counts, "count": count, "scanned": scanned, "failed": failed}


def _declared_defaults(table: str) -> dict[str, dict]:
    cfg_manager = _cfg_manager()
    registry = _package_registry()

    base, only_secret = _base_table(table)
    result: dict[str, dict] = {}
    modules = ["akaribot.core.config.base"]
    for entry in registry.all().values():
        declared_table = entry.manifest.config_table or f"{'bot' if entry.kind == 'adapter' else 'module'}_{entry.name}"
        if declared_table == base or (entry.kind == "adapter" and base.startswith(f"{declared_table}-")):
            if (entry.root / "config.py").is_file():
                modules.append(f"{entry.import_path}.config")
    previous_readonly = cfg_manager.readonly
    cfg_manager.readonly = True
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
        cfg_manager.readonly = previous_readonly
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
    base, secret = _base_table(table.lower())
    resolved = _cfg_manager()._resolve_table(base, fallback=False)
    return ("secret" if resolved == "config" else f"{resolved}_secret") if secret else resolved


def main(argv: list[str] | None = None) -> int:
    """入口。

    :param argv: 命令行参数，默认使用 ``sys.argv[1:]``。
    :return: 进程退出码。
    """
    parser = argparse.ArgumentParser(
        prog="python -m akaribot.core.entrypoints.config",
        description=t_core("entrypoint.config.help.desc"),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    schema = sub.add_parser("schema", help=t_core("entrypoint.config.help.schema"))
    schema.add_argument("--table", required=True)
    schema.add_argument("--json", action="store_true")

    get = sub.add_parser("get", help=t_core("entrypoint.config.help.get"))
    get.add_argument("key")
    get.add_argument("--table", required=True)
    get.add_argument("--json", action="store_true")

    set_ = sub.add_parser("set", help=t_core("entrypoint.config.help.set"))
    set_.add_argument("key")
    set_.add_argument("value")
    set_.add_argument("--table", required=True)
    set_.add_argument("--json", action="store_true")

    sync = sub.add_parser("sync", help=t_core("entrypoint.config.help.sync"))
    sync_target = sync.add_mutually_exclusive_group(required=True)
    sync_target.add_argument("--package", help=t_core("entrypoint.config.help.sync_package"))
    sync_target.add_argument(
        "--packages", nargs="+", metavar="PACKAGE", help=t_core("entrypoint.config.help.sync_packages")
    )
    sync.add_argument("--json", action="store_true")

    placeholders = sub.add_parser("placeholders", help=t_core("entrypoint.config.help.placeholders"))
    placeholders.add_argument("--tables", help=t_core("entrypoint.config.help.placeholders_tables"))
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
                print(
                    t_core(
                        "entrypoint.config.placeholders.summary",
                        count=report["count"],
                        scanned=len(report["scanned"]),
                    )
                )
                if report["failed"]:
                    delimiter = t_core("message.delimiter")
                    detail = delimiter.join(
                        f"{name}{t_core('message.brackets', msg=reason)}" for name, reason in report["failed"].items()
                    )
                    print(t_core("entrypoint.config.placeholders.failed", count=len(report["failed"]), detail=detail))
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
            table = _resolve_table(args.table)
            meta = _declared_defaults(table).get(args.key, {})
            value = _cfg_manager().get(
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
            table = _resolve_table(args.table)
            value = _coerce(table, args.key, args.value)
            meta = _declared_defaults(table).get(args.key, {})
            _cfg_manager().edit_write(
                args.key,
                value,
                secret=bool(meta.get("secret")),
                table_name=None if meta and meta.get("table_name") is None else table,
            )
            if args.json:
                json.dump({"key": args.key, "value": value}, sys.stdout, ensure_ascii=False)
                sys.stdout.write("\n")
            return 0

        batch_mode = args.packages is not None
        requested = list(dict.fromkeys(args.packages)) if batch_mode else [args.package]
        resolved_entries: list[tuple[str, Any]] = []
        for package_name in requested:
            entry = _entry_for_dist(package_name)
            if entry is None:
                print(
                    t_core("entrypoint.config.error.package_not_installed", package=repr(package_name)), file=sys.stderr
                )
                return 2
            resolved_entries.append((package_name, entry))
        cfg_manager = _cfg_manager()

        # 连接多语言快照后导入模板，使新写入的配置项附带已翻译的注释。
        _connect_locale()
        synced: list[tuple[str, str | None, bool]] = []
        for package_name, entry in resolved_entries:
            if package_name == "akari-bot-core":
                importlib.import_module("akaribot.core.config.base")
                from akaribot.core.config.jobqueue import bootstrap_jobqueue_config

                bootstrap_jobqueue_config()
                synced.append((package_name, "config", True))
                continue
            module_name = f"{entry.import_path}.config"
            try:
                importlib.import_module(module_name)
            except ModuleNotFoundError as exc:
                # 包未提供模块配置模板时属于正常状态，例如无专属配置表的内置模块。
                if exc.name != module_name:
                    raise
                print(t_core("entrypoint.config.sync.no_template", package=package_name), file=sys.stderr)
                synced.append((package_name, None, False))
                continue
            synced.append((package_name, entry.manifest.config_table, True))

        # 补齐遗留多语言注释标记并保存后，再重新加载以读取模板直接写入磁盘的配置表。
        cfg_manager.repair_i18n_comments()
        cfg_manager.save()
        if any(has_template for _, _, has_template in synced):
            cfg_manager.load()

        results: list[dict[str, Any]] = []
        for package_name, table, has_template in synced:
            if not has_template:
                results.append({"package": package_name, "table": None, "keys": 0, "placeholders": []})
                continue
            items = _schema(table) if table else []
            placeholders = [item["key"] for item in items if item["is_placeholder"]]
            results.append({"package": package_name, "table": table, "keys": len(items), "placeholders": placeholders})

        if args.json:
            payload: dict[str, Any] = {"results": results} if batch_mode else results[0]
            json.dump(payload, sys.stdout, ensure_ascii=False)
            sys.stdout.write("\n")
        else:
            for (package_name, table, has_template), item in zip(synced, results, strict=True):
                if not has_template:
                    continue
                placeholders = item["placeholders"]
                print(
                    t_core(
                        "entrypoint.config.sync.row",
                        package=package_name,
                        table=table,
                        keys=item["keys"],
                        placeholders=len(placeholders),
                    )
                )
                for key in placeholders:
                    print(t_core("entrypoint.config.sync.placeholder_item", field=key))
        return 0
    except ConfigInputError as exc:
        message_key = "config.error.unknown_field" if exc.unknown else "config.error.invalid_value"
        print(t_core(message_key, field=exc.field), file=sys.stderr)
        return 2
    except KeyError as exc:
        print(t_core("entrypoint.config.error.table_not_found", error=exc), file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - 入口层捕获全部异常，错误信息面向调用方展示。
        print(t_core("entrypoint.config.error.operation_failed", error=exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
