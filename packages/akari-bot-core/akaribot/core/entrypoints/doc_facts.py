"""包结构化数据采集。

文档站点在构建阶段渲染配置字段、适配器能力、包元数据及源码枚举。解析仅通过静态语法树与配置文件读取源码，避免导入目标包触发配置加载等副作用。
"""

from __future__ import annotations

import ast
import hashlib
import importlib
import importlib.util
import io
import json
import os
import sys
import tokenize
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

_COMMENT_PREFIX = "config.comments."
_BOT_ENABLE_COMMENT_KEY = "config.comments.bot.enable"
_CONFIG_FILE = "config.py"
_CONFIG_DIR = "config"
_CORE_CONFIG_TABLE = "config"
_CORE_SECRET_TABLE = "secret"
_FEATURES_FILE = "features.py"
_FEATURES_NAME = "features"
_SECRET_SUFFIX = "_secret"
_ADAPTER_DIR = "adapters"
_MANIFEST_FILE = "manifest.toml"
_CORE_LOCALES_FILE = Path(__file__).resolve().parents[1] / "locales" / "zh_cn.json"
# 配置模板分别由核心、模块与适配器 3 类装饰器声明，基础表名均位于装饰器的首个位置参数。
_CONFIG_DECORATORS = ("on_config", "on_module_config", "on_bot_config")
_SKIP_SCAN_DIRS = frozenset({"docs", "tests", "migrations", "config_migrations", "locales", "assets", "__pycache__"})

_HOOK_STAGE_BY_NAME: dict[str, str] = {
    "SESSION_READY": "会话与消息",
    "SESSION_BEFORE_WAIT": "会话与消息",
    "MESSAGE_NORMALIZED": "会话与消息",
    "COMMAND_PREPARE": "命令处理",
    "COMMAND_BEFORE_PARSE": "命令处理",
    "COMMAND_BEFORE_EXECUTE": "命令处理",
    "COMMAND_ROUTE": "命令处理",
    "COMMAND_UNMATCHED": "命令处理",
    "REGEX_ROUTE": "正则匹配",
    "REGEX_CANDIDATE": "正则匹配",
    "CHANNEL_CLAIM": "正则匹配",
    "REGEX_PREPARE": "正则匹配",
    "REGEX_BEFORE_EXECUTE": "正则匹配",
    "EXECUTION_FINISHED": "执行结果",
    "EXECUTION_ERROR": "执行结果",
    "FINISHED": "执行结果",
    "OUTGOING_BEFORE_SEND": "出站发送",
    "OUTGOING_SENT": "出站发送",
    "OUTGOING_FAILED": "出站发送",
}

_CORE_EXIT_CODE_META: dict[str, tuple[str, str]] = {
    "0": ("正常退出", "Server 退出时整体退出，平台进程退出后停止重启"),
    "33": ("请求重启", "清理导入缓存并重启全部子进程"),
    "78": ("配置错误，无法恢复", "停止该进程，停止自动重启"),
}

_PERMISSION_LEVEL_META: dict[str, tuple[str, str, str]] = {
    "required_admin": (
        "场景管理员",
        "管理当前群组或频道行为（例如启用与停用模块）",
        "平台原生管理员、场景自定义管理员或超级用户",
    ),
    "required_superuser": (
        "超级用户",
        "控制机器人自身状态（例如修改配置、重启）",
        "数据库 `SenderUnionInfo.superuser` 标志，或 `~auth` 单模块授权",
    ),
    "required_base_superuser": (
        "基础超级用户",
        "最高级别敏感操作",
        "`config.toml` 中 `[config].base_superuser` 名单精确匹配",
    ),
}

_PLATFORM_PERMISSION_META: dict[str, tuple[str, str]] = {
    "available": ("身份与基础", "机器人是否可用"),
    "joined": ("身份与基础", "机器人是否已加入当前场景"),
    "is_owner": ("身份与基础", "机器人是否为当前场景群主"),
    "is_admin": ("身份与基础", "机器人是否为当前场景管理员"),
    "can_read_messages": ("消息能力", "能否读取常规消息"),
    "can_read_all_messages": ("消息能力", "能否读取当前场景内的全部消息（包括未提及机器人的消息）"),
    "can_send_messages": ("消息能力", "能否回复当前消息"),
    "can_send_proactive_messages": ("消息能力", "能否主动推送消息（例如定时任务与 RSS）"),
    "can_send_private_messages": ("消息能力", "能否发送私聊消息"),
    "can_react": ("消息能力", "能否对消息添加表情回应"),
    "can_manage_messages": ("管理能力", "能否撤回或管理场景消息"),
    "can_manage_members": ("管理能力", "能否移除或封禁成员"),
    "can_restrict_members": ("管理能力", "能否禁止成员发言"),
    "permissions": ("平台扩展", "校验特定平台的原生权限标识（写法为 `permissions.<名称>`）"),
}

_KE_CODE_DESCRIPTIONS: dict[str, str] = {
    "plain": "纯文本片段，支持控制玩笑替换与二次解析",
    "markdown": "Markdown 文本，平台仅支持纯文本时自动转换",
    "image": "图片元素，支持 URL、`file://`、`base64://` 与 data URI",
    "audio": "本机音频文件",
    "video": "本机视频文件",
    "card": "图文卡片消息元素",
    "i18n": "按会话语言解析的本地化消息元素",
    "mention": "提及用户，格式为 `客户端|用户 ID`",
    "url": "受 URL 审核策略控制的链接",
    "action_text": "可点击填入输入框的操作文本",
    "button": "单个交互按钮元素",
    "button_frame": "按行排布的按钮区域 JSON 数据",
}

_PARSER_ERROR_FEEDBACK: dict[str, str] = {
    "SendMessageFailed": "触发平台错误提示与频率限制文案",
    "AbuseWarning": "仅回显提示与拒绝原因，无需上报异常",
    "ExternalException": "回显异常文本与外部错误说明",
    "NoReportException": "仅回显异常文本，无需上报异常",
    "InvalidHelpDocTypeError": "记录异常日志并提示模块帮助文档类型无效",
}

_BRAND_CATALOG_FILENAME = "catalog.py"
_BRAND_CATALOG_MODULE = "akaribot.assets.brand.catalog"
_BRAND_CATALOG_FUNC = "collect_brand_catalog"

_CACHE_SCHEMA = 1
_CACHE_DIR_ENV = "AKARI_DOC_FACTS_CACHE_DIR"
_CACHE_PATH_ENV = "AKARI_CACHE_PATH"
_INSTANCE_DIR_ENV = "AKARI_INSTANCE_DIR"
_CACHE_DISABLED_VALUES = frozenset({"", "0", "false", "off", "none"})
_SELF_FILE = Path(__file__).resolve()
_STDLIB_IMPORT_MODULE = importlib.import_module


def _resolve_cache_dir() -> Path | None:
    override = os.environ.get(_CACHE_DIR_ENV)
    if override is not None:
        cleaned = override.strip()
        if cleaned.lower() in _CACHE_DISABLED_VALUES:
            return None
        return Path(cleaned).expanduser()
    cache_override = os.environ.get(_CACHE_PATH_ENV)
    if cache_override and cache_override.strip():
        return Path(cache_override.strip()).expanduser() / "doc_facts"
    instance = Path(os.environ.get(_INSTANCE_DIR_ENV) or ".").expanduser().resolve()
    cache_root = instance / "cache"
    # 仅在已初始化的实例目录中启用缓存目录，避免向临时目录写入无关文件。
    if cache_root.is_dir() or (instance / "config" / "config.toml").is_file() or (instance / "akaribot.toml").is_file():
        return cache_root / "doc_facts"
    return None


def _is_brand_candidate(package_dir: Path) -> bool:
    return (
        (package_dir / _BRAND_CATALOG_FILENAME).is_file()
        or (package_dir / "pixel" / "characters").is_dir()
        or (package_dir / "docs" / "config" / "global" / "docs.global.toml").is_file()
    )


def _stat_pair(path: Path) -> tuple[int, int]:
    try:
        st = os.stat(path)
    except OSError:
        return -1, -1
    return st.st_mtime_ns, st.st_size


def _collect_fingerprint(package_dir: Path) -> tuple[list[list[Any]], list[list[Any]], list[list[Any]]]:
    files_map: dict[str, tuple[int, int]] = {}
    dirs_map: dict[str, int] = {}
    external_map: dict[str, tuple[int, int]] = {}

    def _record_file(path: Path) -> None:
        try:
            st = os.stat(path)
        except OSError:
            return
        rel = path.relative_to(package_dir).as_posix()
        files_map[rel] = (st.st_mtime_ns, st.st_size)

    def _record_dir(path: Path) -> None:
        try:
            st = os.stat(path)
        except OSError:
            return
        rel = "." if path == package_dir else path.relative_to(package_dir).as_posix()
        dirs_map[rel] = st.st_mtime_ns

    def _walk(current: Path) -> None:
        _record_dir(current)
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    name = entry.name
                    if entry.is_dir(follow_symlinks=False):
                        if name in _SKIP_SCAN_DIRS:
                            continue
                        _walk(Path(entry.path))
                    elif name.endswith(".py") and entry.is_file(follow_symlinks=False):
                        try:
                            st = entry.stat(follow_symlinks=False)
                        except OSError:
                            continue
                        rel = Path(entry.path).relative_to(package_dir).as_posix()
                        files_map[rel] = (st.st_mtime_ns, st.st_size)
        except OSError:
            return

    _walk(package_dir)

    for rel_dir in ("locales", "assets", "docs/config/global"):
        sub_dir = package_dir / rel_dir
        if sub_dir.is_dir():
            _record_dir(sub_dir)
    for rel_file in (
        "locales/zh_cn.json",
        _MANIFEST_FILE,
        "assets/material_colors.json",
        "docs/config/global/docs.global.toml",
    ):
        sub_file = package_dir / rel_file
        if sub_file.is_file():
            _record_file(sub_file)

    external_map[str(_SELF_FILE)] = _stat_pair(_SELF_FILE)
    external_map[str(_CORE_LOCALES_FILE)] = _stat_pair(_CORE_LOCALES_FILE)
    if package_dir.name == "core" and (package_dir / "builtins").is_dir():
        for sibling in (
            package_dir.parent / "modules" / "core" / _MANIFEST_FILE,
            package_dir.parent / "modules" / "core" / "hooks" / "errors.py",
        ):
            external_map[str(sibling)] = _stat_pair(sibling)
    if (package_dir / "assets" / "material_colors.json").is_file():
        spec = importlib.util.find_spec("webcolors")
        if spec is not None and spec.submodule_search_locations:
            defs_path = Path(next(iter(spec.submodule_search_locations))) / "_definitions.py"
            external_map[str(defs_path)] = _stat_pair(defs_path)
    if _is_brand_candidate(package_dir) and not (package_dir / _BRAND_CATALOG_FILENAME).is_file():
        spec = importlib.util.find_spec(_BRAND_CATALOG_MODULE)
        if spec is not None and spec.origin:
            brand_file = Path(spec.origin).resolve()
            external_map[str(brand_file)] = _stat_pair(brand_file)

    files = [[rel, mtime_ns, size] for rel, (mtime_ns, size) in sorted(files_map.items())]
    dirs = [[rel, mtime_ns] for rel, mtime_ns in sorted(dirs_map.items())]
    external_files = [[path, mtime_ns, size] for path, (mtime_ns, size) in sorted(external_map.items())]
    return files, dirs, external_files


def _cache_file_for(cache_dir: Path, resolved_dir: Path) -> Path:
    digest = hashlib.sha256(str(resolved_dir).encode("utf-8")).hexdigest()[:24]
    return cache_dir / f"{digest}.json"


def _read_cached_facts(cache_file: Path, resolved_dir: Path) -> tuple[dict[str, Any], list[str]] | None:
    try:
        payload = json.loads(cache_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("schema") != _CACHE_SCHEMA or payload.get("package_dir") != str(resolved_dir):
        return None
    facts = payload.get("facts")
    cached_warnings = payload.get("warnings")
    files = payload.get("files")
    dirs = payload.get("dirs")
    external_files = payload.get("external_files")
    if (
        not isinstance(facts, dict)
        or not isinstance(cached_warnings, list)
        or not all(isinstance(item, str) for item in cached_warnings)
        or not isinstance(files, list)
        or not isinstance(dirs, list)
        or not isinstance(external_files, list)
    ):
        return None

    base = str(resolved_dir)
    for entry in files:
        if not isinstance(entry, list) or len(entry) != 3:
            return None
        rel_path, mtime_ns, size = entry
        if not isinstance(rel_path, str):
            return None
        try:
            st = os.stat(os.path.join(base, rel_path))
        except OSError:
            return None
        if st.st_mtime_ns != mtime_ns or st.st_size != size:
            return None

    for entry in dirs:
        if not isinstance(entry, list) or len(entry) != 2:
            return None
        rel_dir, mtime_ns = entry
        if not isinstance(rel_dir, str):
            return None
        target = base if rel_dir == "." else os.path.join(base, rel_dir)
        try:
            st = os.stat(target)
        except OSError:
            return None
        if st.st_mtime_ns != mtime_ns:
            return None

    for entry in external_files:
        if not isinstance(entry, list) or len(entry) != 3:
            return None
        abs_path, mtime_ns, size = entry
        if not isinstance(abs_path, str):
            return None
        try:
            st = os.stat(abs_path)
        except OSError:
            if mtime_ns != -1 or size != -1:
                return None
        else:
            if st.st_mtime_ns != mtime_ns or st.st_size != size:
                return None

    return facts, list(cached_warnings)


def _write_cached_facts(
    cache_file: Path,
    resolved_dir: Path,
    facts: dict[str, Any],
    local_warnings: list[str],
) -> None:
    try:
        files, dirs, external_files = _collect_fingerprint(resolved_dir)
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema": _CACHE_SCHEMA,
            "package_dir": str(resolved_dir),
            "files": files,
            "dirs": dirs,
            "external_files": external_files,
            "facts": facts,
            "warnings": local_warnings,
        }
        tmp_file = cache_file.parent / f".{cache_file.name}.{os.getpid()}.tmp"
        tmp_file.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp_file, cache_file)
    except OSError:
        return


def _collect_package_facts_uncached(package_dir: Path, warnings: list[str]) -> dict[str, Any]:
    try:
        config = _collect_config(package_dir, warnings)
    except Exception:  # noqa: BLE001 - 单个包采集失败不得中断整个文档构建。
        warnings.append(f"{package_dir.name}: 采集配置表失败，已跳过。")
        config = []
    try:
        features, dynamic = _collect_features(package_dir, warnings)
    except Exception:  # noqa: BLE001 - 能力文件与配置表互不影响，失败时仅清空能力映射。
        warnings.append(f"{package_dir.name}: 采集适配器能力失败，已跳过。")
        features, dynamic = {}, []
    facts: dict[str, Any] = {"config": config, "features": features}
    if dynamic:
        # 这些能力的取值在运行时取决于配置，前端仅渲染布尔项，因此来源信息与能力表分开存放。
        facts["features_dynamic"] = dynamic
    try:
        manifest = _collect_manifest(package_dir, warnings)
    except Exception:  # noqa: BLE001 - 单个包清单解析失败不得阻断其余文档生成。
        warnings.append(f"{package_dir.name}: 采集包清单失败，已跳过。")
        manifest = None
    if manifest is not None:
        facts["manifest"] = manifest
    try:
        aliases = _collect_aliases(package_dir, warnings)
    except Exception:  # noqa: BLE001 - 别名采集失败不得阻断其余文档生成。
        warnings.append(f"{package_dir.name}: 采集模块别名失败，已跳过。")
        aliases = []
    if aliases:
        facts["aliases"] = aliases
    try:
        core_enums = _collect_core_enums(package_dir, warnings)
    except Exception:  # noqa: BLE001 - 核心静态枚举采集失败不得阻断构建。
        warnings.append(f"{package_dir.name}: 采集核心静态枚举失败，已跳过。")
        core_enums = None
    if core_enums:
        facts["core_enums"] = core_enums
    try:
        brand_catalog = _collect_brand_catalog(package_dir, warnings)
    except Exception:  # noqa: BLE001 - 品牌资源目录采集失败不得阻断构建。
        warnings.append(f"{package_dir.name}: 采集品牌目录失败，已跳过。")
        brand_catalog = None
    if brand_catalog:
        facts["brand_catalog"] = brand_catalog
    try:
        color_catalog = _collect_color_catalog(package_dir, warnings)
    except Exception:  # noqa: BLE001 - 颜色表采集失败不得阻断构建。
        warnings.append(f"{package_dir.name}: 采集颜色目录失败，已跳过。")
        color_catalog = None
    if color_catalog:
        facts["color_catalog"] = color_catalog
    return facts


def collect_package_facts(package_dir: Path, warnings: list[str]) -> dict[str, Any]:
    """采集配置表、适配器能力、包清单、别名及专用静态数据集。

    :param package_dir: 包的导入目录，配置、清单与能力文件位于该目录下。
    :param warnings: 用于追加采集过程中的失败说明。
    :return: 包含 ``config`` 与 ``features`` 的字典，按需附带 ``features_dynamic``、``manifest``、
        ``aliases``、``core_enums``、``brand_catalog`` 或 ``color_catalog``。
    """
    if not package_dir.is_dir():
        return {"config": [], "features": {}}
    # 品牌目录依赖动态导入，测试补丁替换 `import_module` 时跳过磁盘缓存以反映当前环境。
    use_cache = importlib.import_module is _STDLIB_IMPORT_MODULE
    cache_dir = _resolve_cache_dir() if use_cache else None
    cache_file: Path | None = None
    resolved_dir: Path | None = None
    if cache_dir is not None:
        resolved_dir = package_dir.resolve()
        cache_file = _cache_file_for(cache_dir, resolved_dir)
        cached = _read_cached_facts(cache_file, resolved_dir)
        if cached is not None:
            cached_facts, cached_warnings = cached
            warnings.extend(cached_warnings)
            return cached_facts
    local_warnings: list[str] = []
    facts = _collect_package_facts_uncached(package_dir, local_warnings)
    warnings.extend(local_warnings)
    if cache_file is not None and resolved_dir is not None:
        _write_cached_facts(cache_file, resolved_dir, facts, local_warnings)
    return facts


def _collect_config(package_dir: Path, warnings: list[str]) -> list[dict[str, Any]]:
    trees = _parse_config_modules(package_dir, warnings)
    if not trees:
        return []
    comments = _read_comments(package_dir, warnings)
    bot_enable_comment = _read_bot_enable_comment()
    tables: list[dict[str, Any]] = []
    for tree in trees:
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            call = _config_decorator(node)
            if call is None:
                continue
            base = _decorator_base(call, node, package_dir, warnings)
            if base is None:
                continue
            secret = _decorator_secret(call)
            fields = _config_fields(node)
            if not fields:
                continue
            names = [field["name"] for field in fields]
            table, cfg_name = _resolve_table(call, package_dir, base, secret, names, comments)
            table_secret = secret or table == _CORE_SECRET_TABLE or table.endswith(_SECRET_SUFFIX)
            for field in fields:
                field["secret"] = table_secret
                comment = comments.get(table, {}).get(field["name"], "")
                if not comment and table.startswith("bot_") and not table_secret and field["name"] == "enable":
                    comment = bot_enable_comment
                field["comment"] = comment
            tables.append(
                {
                    "table": table,
                    "file": f"config/{cfg_name}.toml",
                    "secret": table_secret,
                    "fields": fields,
                }
            )
    return sorted(tables, key=lambda item: item["table"])


def _parse_config_modules(package_dir: Path, warnings: list[str]) -> list[ast.Module]:
    single = package_dir / _CONFIG_FILE
    if single.is_file():
        tree = _parse_module(single, package_dir, warnings)
        return [tree] if tree is not None else []
    config_dir = package_dir / _CONFIG_DIR
    if not config_dir.is_dir():
        return []
    trees: list[ast.Module] = []
    for path in sorted(config_dir.glob("*.py")):
        tree = _parse_module(path, package_dir, warnings)
        if tree is not None:
            trees.append(tree)
    return trees


def _parse_module(path: Path, package_dir: Path, warnings: list[str]) -> ast.Module | None:
    if not path.is_file():
        return None
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeDecodeError, SyntaxError) as exc:
        message = f"{package_dir.name}: 解析 {path.name} 失败（{exc}），已跳过。"
        if message not in warnings:
            warnings.append(message)
        return None


def _config_decorator(node: ast.ClassDef) -> ast.Call | None:
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and _symbol_name(decorator.func) in _CONFIG_DECORATORS:
            return decorator
    return None


def _symbol_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _decorator_base(call: ast.Call, node: ast.ClassDef, package_dir: Path, warnings: list[str]) -> str | None:
    if call.args:
        first = call.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str) and first.value:
            return first.value
    warnings.append(f"{package_dir.name}: 配置类 {node.name} 的表名不是字符串字面量，已跳过。")
    return None


def _decorator_secret(call: ast.Call) -> bool:
    for keyword in call.keywords:
        if keyword.arg == "secret" and isinstance(keyword.value, ast.Constant):
            return keyword.value.value is True
    return False


def _decorator_table_type(call: ast.Call) -> str:
    name = _symbol_name(call.func)
    if name == "on_bot_config":
        return "bot"
    if name == "on_module_config":
        return "module"
    if len(call.args) >= 2:
        second = call.args[1]
        if isinstance(second, ast.Constant) and isinstance(second.value, str):
            return second.value
    for keyword in call.keywords:
        if keyword.arg == "table_type" and isinstance(keyword.value, ast.Constant):
            if isinstance(keyword.value.value, str):
                return keyword.value.value
    return ""


def _resolve_table(
    call: ast.Call,
    package_dir: Path,
    base: str,
    secret: bool,
    names: list[str],
    comments: dict[str, dict[str, str]],
) -> tuple[str, str]:
    if _symbol_name(call.func) == "on_config":
        table_type = _decorator_table_type(call)
        table_name = f"{table_type}_{base}" if table_type else base
        if table_name == _CORE_CONFIG_TABLE:
            # 核心密钥保存在 `config.toml` 的 `[secret]` 配置表内，此处直接返回固定表名，避免拼接 `_secret` 后缀。
            return (_CORE_SECRET_TABLE if secret else _CORE_CONFIG_TABLE), _CORE_CONFIG_TABLE
        target = f"{table_name}{_SECRET_SUFFIX}" if secret else table_name
        return target, table_name
    matched = _match_table(names, comments, secret)
    table = matched or _fallback_table(package_dir, base, secret)
    return table, _public_table(table)


def _read_bot_enable_comment() -> str:
    if not _CORE_LOCALES_FILE.is_file():
        return ""
    try:
        payload = json.loads(_CORE_LOCALES_FILE.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return ""
    if not isinstance(payload, dict):
        return ""
    value = payload.get(_BOT_ENABLE_COMMENT_KEY, "")
    return value if isinstance(value, str) else ""


def _config_fields(node: ast.ClassDef) -> list[dict[str, Any]]:
    fields: list[dict[str, Any]] = []
    for item in node.body:
        field = _config_field(item)
        if field is not None:
            fields.append(field)
    return fields


def _config_field(node: ast.stmt) -> dict[str, Any] | None:
    if isinstance(node, ast.AnnAssign):
        target, annotation, value = node.target, node.annotation, node.value
    elif isinstance(node, ast.Assign) and len(node.targets) == 1:
        target, annotation, value = node.targets[0], None, node.value
    else:
        return None
    if not isinstance(target, ast.Name) or target.id.startswith("_"):
        return None
    default, required = _field_default(value)
    return {
        "name": target.id,
        "type": ast.unparse(annotation) if annotation is not None else "",
        "default": default,
        "secret": False,
        "comment": "",
        "required": required,
    }


def _field_default(value: ast.expr | None) -> tuple[Any, bool]:
    if value is None:
        return None, True
    try:
        default = ast.literal_eval(value)
    except (ValueError, TypeError, SyntaxError, RecursionError, MemoryError):
        # 名称与调用的结果在运行时才确定，展示源码文本比为空更有参考价值。
        return ast.unparse(value), False
    try:
        json.dumps(default)
    except (TypeError, ValueError):
        return ast.unparse(value), False
    return default, False


def _read_comments(package_dir: Path, warnings: list[str]) -> dict[str, dict[str, str]]:
    path = package_dir / "locales" / "zh_cn.json"
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        warnings.append(f"{package_dir.name}: 解析 locales/zh_cn.json 失败（{exc}），配置说明留空。")
        return {}
    if not isinstance(payload, dict):
        warnings.append(f"{package_dir.name}: locales/zh_cn.json 不是对象，配置说明留空。")
        return {}
    comments: dict[str, dict[str, str]] = {}
    # locale 使用扁平点号键，表名与字段名称由键路径切分，值不是字符串的条目视为未提供说明。
    for key, value in payload.items():
        if not isinstance(key, str) or not key.startswith(_COMMENT_PREFIX) or not isinstance(value, str):
            continue
        parts = key[len(_COMMENT_PREFIX) :].split(".")
        if len(parts) == 2:
            comments.setdefault(parts[0], {})[parts[1]] = value
    return comments


def _match_table(names: list[str], comments: dict[str, dict[str, str]], secret: bool) -> str:
    # 字段集合全部匹配时才认定为该配置表，并按敏感标记区分公开表与密钥表。
    wanted = set(names)
    tables = sorted(
        table
        for table, fields in comments.items()
        if wanted <= set(fields) and table.endswith(_SECRET_SUFFIX) == secret
    )
    return tables[0] if tables else ""


def _fallback_table(package_dir: Path, base: str, secret: bool) -> str:
    # 注释缺失时按目录约定推断表名，适配器目录下为平台配置表，其余为模块配置表。
    prefix = "bot" if package_dir.parent.name == _ADAPTER_DIR else "module"
    table = f"{prefix}_{base}"
    return f"{table}{_SECRET_SUFFIX}" if secret else table


def _public_table(table: str) -> str:
    return table[: -len(_SECRET_SUFFIX)] if table.endswith(_SECRET_SUFFIX) else table


def _collect_features(package_dir: Path, warnings: list[str]) -> tuple[dict[str, bool], list[str]]:
    tree = _parse_module(package_dir / _FEATURES_FILE, package_dir, warnings)
    if tree is None:
        return {}, []
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name) or target.id != _FEATURES_NAME:
            continue
        value = node.value
        if isinstance(value, ast.Call) and _symbol_name(value.func).endswith("Features"):
            return _features_from_call(value)
    return {}, []


def _features_from_call(call: ast.Call) -> tuple[dict[str, bool], list[str]]:
    features: dict[str, bool] = {}
    dynamic: list[str] = []
    for keyword in call.keywords:
        if keyword.arg is None:
            continue
        if isinstance(keyword.value, ast.Constant) and isinstance(keyword.value.value, bool):
            features[keyword.arg] = keyword.value.value
        else:
            # 来自配置的开关在运行时确定取值，与能力表分开记录，避免非布尔值混入能力映射。
            dynamic.append(keyword.arg)
    return features, dynamic


def _dataset(
    columns: list[dict[str, Any]],
    rows: list[dict[str, str]],
    *,
    label_key: str,
    code_label: bool = True,
) -> dict[str, Any]:
    return {
        "columns": columns,
        "rows": rows,
        "labelKey": label_key,
        "codeLabel": code_label,
    }


def _resolve_manifest_path(package_dir: Path) -> Path | None:
    direct = package_dir / _MANIFEST_FILE
    if direct.is_file():
        return direct
    # `akari-bot-core` 的清单文件存放在内置模块目录，核心运行时目录沿用同一份元数据。
    if package_dir.name == "core" and (package_dir / "builtins").is_dir():
        sibling = package_dir.parent / "modules" / "core" / _MANIFEST_FILE
        if sibling.is_file():
            return sibling
    return None


def _collect_manifest(package_dir: Path, warnings: list[str]) -> dict[str, Any] | None:
    path = _resolve_manifest_path(package_dir)
    if path is None:
        return None
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        warnings.append(f"{package_dir.name}: 解析 manifest.toml 失败（{exc}），已跳过。")
        return None
    if not isinstance(raw, dict):
        return None
    owned = raw.get("owned_tables")
    provides = raw.get("provides_modules")
    config_table = raw.get("config_table")
    requires_api = raw.get("requires_core_api")
    return {
        "owned_tables": [item for item in owned if isinstance(item, str)] if isinstance(owned, list) else [],
        "provides_modules": [item for item in provides if isinstance(item, str)] if isinstance(provides, list) else [],
        "config_table": config_table if isinstance(config_table, str) else "",
        "requires_core_api": requires_api if isinstance(requires_api, str) else "",
    }


def _iter_package_python_files(package_dir: Path) -> list[Path]:
    if not package_dir.is_dir():
        return []
    result: list[Path] = []
    for path in sorted(package_dir.rglob("*.py")):
        rel_parts = path.relative_to(package_dir).parts
        if any(part in _SKIP_SCAN_DIRS for part in rel_parts[:-1]):
            continue
        if len(rel_parts) == 1 and rel_parts[0] in {_CONFIG_FILE, _FEATURES_FILE}:
            continue
        result.append(path)
    return result


def _aliases_from_expr(expr: ast.expr) -> list[str]:
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str) and expr.value:
        return [expr.value]
    if isinstance(expr, (ast.List, ast.Tuple, ast.Set)):
        return [
            elt.value for elt in expr.elts if isinstance(elt, ast.Constant) and isinstance(elt.value, str) and elt.value
        ]
    if isinstance(expr, ast.Dict):
        return [
            key.value for key in expr.keys if isinstance(key, ast.Constant) and isinstance(key.value, str) and key.value
        ]
    return []


def _collect_aliases(package_dir: Path, warnings: list[str]) -> list[str]:
    aliases: list[str] = []
    seen: set[str] = set()
    for path in _iter_package_python_files(package_dir):
        tree = _parse_module(path, package_dir, warnings)
        if tree is None:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or _symbol_name(node.func) != "module":
                continue
            for keyword in node.keywords:
                if keyword.arg != "alias":
                    continue
                for alias in _aliases_from_expr(keyword.value):
                    if alias not in seen:
                        seen.add(alias)
                        aliases.append(alias)
    return aliases


def _line_comments(source: str) -> dict[int, str]:
    comments: dict[int, str] = {}
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type == tokenize.COMMENT:
            comments[tok.start[0]] = tok.string[1:].strip()
    return comments


def _collect_hook_points(package_dir: Path, warnings: list[str]) -> dict[str, Any] | None:
    path = package_dir / "builtins" / "parser" / "hooks" / "points.py"
    if not path.is_file():
        return None
    source = path.read_text(encoding="utf-8")
    tree = _parse_module(path, package_dir, warnings)
    if tree is None:
        return None
    comments = _line_comments(source)
    rows: list[dict[str, str]] = []
    for node in tree.body:
        if not isinstance(node, ast.ClassDef) or node.name != "HookPoint":
            continue
        for stmt in node.body:
            if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1:
                continue
            target = stmt.targets[0]
            if not isinstance(target, ast.Name) or not isinstance(stmt.value, ast.Constant):
                continue
            if not isinstance(stmt.value.value, str):
                continue
            name = target.id
            description = comments.get(stmt.lineno - 1, "").rstrip("。")
            rows.append(
                {
                    "stage": _HOOK_STAGE_BY_NAME.get(name, "其他"),
                    "name": name,
                    "value": stmt.value.value,
                    "description": description,
                }
            )
    if not rows:
        return None
    return _dataset(
        [
            {"key": "stage", "label": "阶段"},
            {"key": "name", "label": "HookPoint", "code": True},
            {"key": "value", "label": "入口标识", "code": True},
            {"key": "description", "label": "触发时机与用途"},
        ],
        rows,
        label_key="name",
        code_label=True,
    )


def _collect_exit_codes(package_dir: Path, warnings: list[str]) -> dict[str, Any] | None:
    path = package_dir / "entrypoints" / "run.py"
    tree = _parse_module(path, package_dir, warnings)
    if tree is None:
        return None
    found: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare) or len(node.ops) != 1 or not isinstance(node.ops[0], ast.Eq):
            continue
        if not isinstance(node.left, ast.Attribute) or node.left.attr != "exitcode":
            continue
        right = node.comparators[0]
        if isinstance(right, ast.Constant) and isinstance(right.value, int) and right.value not in found:
            found.append(right.value)
    if not found:
        return None
    rows: list[dict[str, str]] = []
    for code_num in sorted(found):
        key = str(code_num)
        meaning, action = _CORE_EXIT_CODE_META.get(key, ("特定退出状态", "按守护进程规则处理"))
        rows.append({"code": key, "meaning": meaning, "action": action})
    rows.append(
        {
            "code": "其他",
            "meaning": "异常退出",
            "action": "平台进程自动重启，同一实例在 60 秒内连续失败 3 次后停止重启",
        }
    )
    return _dataset(
        [
            {"key": "code", "label": "退出码", "code": True},
            {"key": "meaning", "label": "含义"},
            {"key": "action", "label": "守护进程操作"},
        ],
        rows,
        label_key="code",
        code_label=True,
    )


def _format_assign_params(cls_node: ast.ClassDef, classes: dict[str, ast.ClassDef]) -> str:
    current: ast.ClassDef | None = cls_node
    visited: set[str] = set()
    while current is not None and current.name not in visited:
        visited.add(current.name)
        for item in current.body:
            if isinstance(item, ast.FunctionDef) and item.name == "assign":
                args = item.args
                pos = args.args[1:] if args.args and args.args[0].arg in {"cls", "self"} else args.args
                defaults = [None] * (len(pos) - len(args.defaults)) + list(args.defaults)
                parts: list[str] = []
                if args.vararg:
                    parts.append(f"*{args.vararg.arg}")
                for arg, default in zip(pos, defaults):
                    parts.append(f"{arg.arg}={ast.unparse(default)}" if default is not None else arg.arg)
                for arg, default in zip(args.kwonlyargs, args.kw_defaults):
                    parts.append(f"{arg.arg}={ast.unparse(default)}" if default is not None else arg.arg)
                if args.kwarg:
                    parts.append(f"**{args.kwarg.arg}")
                return ", ".join(parts)
        base_name = next((_symbol_name(base) for base in current.bases if _symbol_name(base) in classes), "")
        current = classes.get(base_name)
    return ""


def _collect_message_elements(package_dir: Path, warnings: list[str]) -> dict[str, Any] | None:
    internal_tree = _parse_module(package_dir / "builtins" / "message" / "internal.py", package_dir, warnings)
    elements_tree = _parse_module(package_dir / "builtins" / "message" / "elements.py", package_dir, warnings)
    if internal_tree is None or elements_tree is None:
        return None
    classes = {node.name: node for node in elements_tree.body if isinstance(node, ast.ClassDef)}
    rows: list[dict[str, str]] = []
    for stmt in internal_tree.body:
        if not isinstance(stmt, ast.Assign) or not isinstance(stmt.value, ast.Attribute):
            continue
        if stmt.value.attr != "assign" or not isinstance(stmt.value.value, ast.Name):
            continue
        first_target = stmt.targets[0]
        if not isinstance(first_target, ast.Name):
            continue
        cls_node = classes.get(stmt.value.value.id)
        if cls_node is None:
            continue
        summary = (ast.get_docstring(cls_node) or "").splitlines()
        description = summary[0].strip().rstrip("。") if summary else ""
        params = _format_assign_params(cls_node, classes)
        rows.append(
            {
                "constructor": f"{first_target.id}()",
                "params": params,
                "description": description,
            }
        )
    if not rows:
        return None
    return _dataset(
        [
            {"key": "constructor", "label": "构造器", "code": True},
            {"key": "params", "label": "参数与默认值", "code": True},
            {"key": "description", "label": "说明"},
        ],
        rows,
        label_key="constructor",
        code_label=True,
    )


def _collect_permission_levels(package_dir: Path, warnings: list[str]) -> dict[str, Any] | None:
    tree = _parse_module(package_dir / "component.py", package_dir, warnings)
    if tree is None:
        return None
    param_names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "module":
            param_names = {arg.arg for arg in (*node.args.args, *node.args.kwonlyargs)}
            break
    if not param_names:
        return None
    rows: list[dict[str, str]] = [
        {
            "level": "普通用户",
            "scope": "面向所有聊天成员开放",
            "source": "默认角色",
            "param": "默认值（未传参数）",
        }
    ]
    for param in ("required_admin", "required_superuser", "required_base_superuser"):
        if param in param_names:
            level, scope, source = _PERMISSION_LEVEL_META[param]
            rows.append({"level": level, "scope": scope, "source": source, "param": f"{param}=True"})
    return _dataset(
        [
            {"key": "level", "label": "角色层级"},
            {"key": "scope", "label": "适用场景"},
            {"key": "source", "label": "获得方式"},
            {"key": "param", "label": "代码声明参数", "code": True},
        ],
        rows,
        label_key="level",
        code_label=False,
    )


def _collect_platform_permissions(package_dir: Path, warnings: list[str]) -> dict[str, Any] | None:
    tree = _parse_module(package_dir / "builtins" / "session" / "bot_state.py", package_dir, warnings)
    if tree is None:
        return None
    rows: list[dict[str, str]] = []
    for node in tree.body:
        if not isinstance(node, ast.ClassDef) or node.name != "BotState":
            continue
        for stmt in node.body:
            if not isinstance(stmt, ast.AnnAssign) or not isinstance(stmt.target, ast.Name):
                continue
            field_name = stmt.target.id
            if field_name in {"raw", "error"} or field_name.startswith("_"):
                continue
            category, description = _PLATFORM_PERMISSION_META.get(field_name, ("平台能力", field_name))
            display_field = "permissions.<名称>" if field_name == "permissions" else field_name
            rows.append({"category": category, "field": display_field, "description": description})
    if not rows:
        return None
    return _dataset(
        [
            {"key": "category", "label": "类别"},
            {"key": "field", "label": "字段", "code": True},
            {"key": "description", "label": "含义"},
        ],
        rows,
        label_key="field",
        code_label=True,
    )


def _kecode_branch_params(statements: list[ast.stmt]) -> list[str]:
    names: list[str] = []
    for stmt in statements:
        for node in ast.walk(stmt):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if (
                    isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "parsed_params"
                    and node.func.attr in {"get", "pop"}
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)
                ):
                    key = node.args[0].value
                    if key not in names:
                        names.append(key)
            elif (
                isinstance(node, ast.Subscript)
                and isinstance(node.value, ast.Name)
                and node.value.id == "parsed_params"
                and isinstance(node.slice, ast.Constant)
                and isinstance(node.slice.value, str)
            ):
                key = node.slice.value
                if key not in names:
                    names.append(key)
    return names


def _collect_ke_codes(package_dir: Path, warnings: list[str]) -> dict[str, Any] | None:
    tree = _parse_module(package_dir / "builtins" / "message" / "chain.py", package_dir, warnings)
    if tree is None:
        return None
    match_fn = next(
        (node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "match_kecode"),
        None,
    )
    if match_fn is None:
        return None
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    for node in ast.walk(match_fn):
        if not isinstance(node, ast.If):
            continue
        test = node.test
        if not (
            isinstance(test, ast.Compare)
            and isinstance(test.left, ast.Name)
            and test.left.id == "element_type"
            and len(test.ops) == 1
            and isinstance(test.ops[0], ast.Eq)
            and isinstance(test.comparators[0], ast.Constant)
            and isinstance(test.comparators[0].value, str)
        ):
            continue
        ke_type = test.comparators[0].value
        if ke_type in seen:
            continue
        seen.add(ke_type)
        params = _kecode_branch_params(node.body)
        rows.append(
            {
                "type": ke_type,
                "params": "、".join(params),
                "description": _KE_CODE_DESCRIPTIONS.get(ke_type, ke_type),
            }
        )
    if not rows:
        return None
    return _dataset(
        [
            {"key": "type", "label": "类型", "code": True},
            {"key": "params", "label": "参数", "code": True},
            {"key": "description", "label": "说明"},
        ],
        rows,
        label_key="type",
        code_label=True,
    )


def _collect_parser_errors(package_dir: Path, warnings: list[str]) -> dict[str, Any] | None:
    errors_path = package_dir.parent / "modules" / "core" / "hooks" / "errors.py"
    tree = _parse_module(errors_path, package_dir, warnings)
    if tree is None:
        return None
    fn = next(
        (node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "_execution_error"),
        None,
    )
    if fn is None:
        return None
    found: list[str] = []
    for node in ast.walk(fn):
        if not isinstance(node, ast.Call) or _symbol_name(node.func) != "isinstance" or len(node.args) != 2:
            continue
        second = node.args[1]
        if isinstance(second, ast.Name) and second.id not in found:
            found.append(second.id)
    if not found:
        return None
    rows = [{"exception": name, "feedback": _PARSER_ERROR_FEEDBACK.get(name, name)} for name in found]
    rows.append({"exception": "其他异常", "feedback": "回显错误详情、上报场景与问题反馈地址，并发送错误报告"})
    return _dataset(
        [
            {"key": "exception", "label": "异常", "code": True},
            {"key": "feedback", "label": "反馈"},
        ],
        rows,
        label_key="exception",
        code_label=True,
    )


def _collect_core_enums(package_dir: Path, warnings: list[str]) -> dict[str, dict[str, Any]] | None:
    if not (package_dir / "builtins" / "parser" / "hooks" / "points.py").is_file():
        return None
    collectors = {
        "hook_points": _collect_hook_points,
        "exit_codes": _collect_exit_codes,
        "message_elements": _collect_message_elements,
        "permission_levels": _collect_permission_levels,
        "platform_permissions": _collect_platform_permissions,
        "ke_codes": _collect_ke_codes,
        "parser_errors": _collect_parser_errors,
    }
    result: dict[str, dict[str, Any]] = {}
    for key, collector in collectors.items():
        dataset = collector(package_dir, warnings)
        if dataset is not None:
            result[key] = dataset
    return result or None


def _dict_items_and_spreads(tree: ast.Module, var_name: str) -> tuple[list[tuple[str, ast.expr]], list[str]]:
    items: list[tuple[str, ast.expr]] = []
    spreads: list[str] = []
    for node in tree.body:
        value: ast.expr | None = None
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == var_name for target in node.targets
        ):
            value = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == var_name:
            value = node.value
        if not isinstance(value, ast.Dict):
            continue
        for key_node, val_node in zip(value.keys, value.values):
            if key_node is None and isinstance(val_node, ast.Name):
                spreads.append(val_node.id)
            elif isinstance(key_node, ast.Constant) and isinstance(key_node.value, str):
                items.append((key_node.value, val_node))
    return items, spreads


def _load_brand_catalog_collector(package_dir: Path) -> Callable[[Path, list[str]], dict[str, Any] | None] | None:
    local_path = package_dir / _BRAND_CATALOG_FILENAME
    loaded = sys.modules.get(_BRAND_CATALOG_MODULE)
    if local_path.is_file():
        loaded_file = getattr(loaded, "__file__", None)
        if loaded is not None and loaded_file and Path(loaded_file).resolve() == local_path.resolve():
            collector = getattr(loaded, _BRAND_CATALOG_FUNC, None)
            if callable(collector):
                return collector
        spec = importlib.util.spec_from_file_location("_akaribot_brand_catalog_local", local_path)
        if spec is not None and spec.loader is not None:
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            collector = getattr(module, _BRAND_CATALOG_FUNC, None)
            if callable(collector):
                return collector
    try:
        module = importlib.import_module(_BRAND_CATALOG_MODULE)
    except ModuleNotFoundError:
        return None
    collector = getattr(module, _BRAND_CATALOG_FUNC, None)
    return collector if callable(collector) else None


def _collect_brand_catalog(package_dir: Path, warnings: list[str]) -> dict[str, dict[str, Any]] | None:
    # 仅在目录存在品牌目录入口、像素角色目录或全局文档元数据时尝试采集，避免常规包触发额外加载。
    if not _is_brand_candidate(package_dir):
        return None
    collector = _load_brand_catalog_collector(package_dir)
    if collector is None:
        return None
    return collector(package_dir, warnings)


def _read_webcolors_css3_ast(package_dir: Path, warnings: list[str]) -> dict[str, str]:
    spec = importlib.util.find_spec("webcolors")
    if spec is None or not spec.submodule_search_locations:
        return {}
    defs_path = Path(next(iter(spec.submodule_search_locations))) / "_definitions.py"
    tree = _parse_module(defs_path, package_dir, warnings)
    if tree is None:
        return {}
    items, _ = _dict_items_and_spreads(tree, "_CSS3_NAMES_TO_HEX")
    result: dict[str, str] = {}
    for key, val in items:
        if isinstance(val, ast.Constant) and isinstance(val.value, str):
            result[key] = val.value
    return result


def _collect_color_catalog(package_dir: Path, warnings: list[str]) -> dict[str, dict[str, Any]] | None:
    material_path = package_dir / "assets" / "material_colors.json"
    if not material_path.is_file():
        return None
    columns = [
        {"key": "name", "label": "名称", "code": True},
        {"key": "hex", "label": "色值", "code": True},
        {"key": "preview", "label": "预览", "swatch": True},
    ]
    catalog: dict[str, dict[str, Any]] = {}
    try:
        material_raw = json.loads(material_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        warnings.append(f"{package_dir.name}: 解析 material_colors.json 失败（{exc}），已跳过。")
        material_raw = {}
    if isinstance(material_raw, dict) and material_raw:
        material_rows = [
            {"name": str(name), "hex": str(hex_val), "preview": str(hex_val)}
            for name, hex_val in material_raw.items()
            if isinstance(name, str) and isinstance(hex_val, str)
        ]
        if material_rows:
            catalog["material"] = _dataset(columns, material_rows, label_key="name", code_label=True)
    css_map: dict[str, str] = {}
    init_tree = _parse_module(package_dir / "__init__.py", package_dir, warnings)
    if init_tree is not None:
        css_items, _ = _dict_items_and_spreads(init_tree, "css_names_to_hex")
        uses_webcolors = any(
            isinstance(node, ast.Import) and any(alias.name == "webcolors" for alias in node.names)
            for node in init_tree.body
        )
        if uses_webcolors:
            css_map.update(_read_webcolors_css3_ast(package_dir, warnings))
        for key, val in css_items:
            if isinstance(val, ast.Constant) and isinstance(val.value, str):
                css_map[key] = val.value
    if css_map:
        css_rows = [{"name": name, "hex": css_map[name], "preview": css_map[name]} for name in sorted(css_map)]
        catalog["css"] = _dataset(columns, css_rows, label_key="name", code_label=True)
    return catalog or None
