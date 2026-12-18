"""构建阶段采集 CLI 命令树、命令分组与 CLI/TUI 结构化清单，供文档站点渲染。"""

from __future__ import annotations

import ast
import copy
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from .chat_i18n import normalize_locale_tag

MAX_PATH_DEPTH = 3

_CLI_ROOT = Path(__file__).resolve().parents[1]
_TUI_APP_PATH = _CLI_ROOT / "tui" / "app.py"
_TUI_GRAPHICS_PATH = _CLI_ROOT / "tui" / "terminal_graphics.py"
_CLI_LOCALES_DIR = _CLI_ROOT / "locales"
_NEW_COMMAND_PATH = _CLI_ROOT / "commands" / "new.py"

_AST_CACHE: dict[Path, tuple[int, int, ast.Module]] = {}
_LOCALE_CACHE: dict[str, tuple[tuple[tuple[Path, int, int], ...], dict[str, str]]] = {}
_CLI_COMMANDS_CACHE: tuple[Any, Any, Any, dict[str, dict[str, Any]]] | None = None
_TOP_SUMMARIES_CACHE: tuple[Any, Any, Any, dict[str, str]] | None = None
_CLI_FACTS_CACHE: dict[str, tuple[tuple[tuple[Path, int, int], ...], dict[str, dict[str, Any]]]] = {}

# 顶层命令的文档分类与展示顺序，新注册但未归类的顶层命令自动追加至末尾。
_CLI_GROUP_ORDER: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("实例与运行", ("init", "run", "service", "instance", "logs")),
    ("扩展与配置", ("module", "adapter", "config", "db")),
    ("环境与诊断", ("venv", "workspace", "doctor", "migrate")),
    ("开发与界面", ("tui", "test", "new", "docs")),
)

_TUI_KEY_DISPLAY: dict[str, str] = {
    "question_mark": "?",
    "left": "←",
    "right": "→",
    "up": "↑",
    "down": "↓",
    "space": "Space",
    "escape": "Esc",
    "enter": "Enter",
    "tab": "Tab",
}

_TUI_KEY_SYNTAX_ROWS: tuple[tuple[str, str], ...] = (
    ("刷新", "r"),
    ("搜索 / 过滤", "/"),
    ("返回上一级（清空搜索，搜索框为空时焦点返回列表）", "Esc"),
    ("列表项默认操作", "Enter"),
    ("选择 / 全选 / 清空选择（多选页）", "Space / a / c"),
    ("新建 / 新增", "n"),
    ("安装 / 卸载 / 更新", "i / u / U"),
    ("删除 / 移除（弹出模态确认框）", "Ctrl+D"),
    ("保存", "Ctrl+S"),
    ("在外部打开", "o"),
    ("开关切换（启用、加载）", "e"),
    ("预览 / 试运行", "p"),
    ("当前页低频操作菜单", "m"),
    ("翻页 / 首页与末页", "[ / ]、g / G"),
)


def collect_cli_commands() -> dict[str, dict[str, Any]]:
    """返回以命令路径为键的用法、摘要、参数与选项清单。

    采集在构建阶段执行，导入或遍历失败时返回空映射，站点其余内容正常生成。
    """
    global _CLI_COMMANDS_CACHE
    try:
        key = _cli_command_cache_key()
        if _CLI_COMMANDS_CACHE is not None and _CLI_COMMANDS_CACHE[:3] == key:
            return copy.deepcopy(_CLI_COMMANDS_CACHE[3])
        root = _root_click_command()
        result = _walk(root, ())
        _CLI_COMMANDS_CACHE = (*key, copy.deepcopy(result))
        return result
    except Exception:
        return {}


def collect_cli_groups(commands: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, list[dict[str, str]]]:
    """按顶层命令整理 CLI 子命令清单，并在 ``"*"`` 键下汇总顶层命令导航。

    :param commands: 由 :func:`collect_cli_commands` 采集的命令映射，默认现场采集。
    :return: 以顶层命令名及 ``"*"`` 为键的命令概要列表，供 ``<CliCommandList />`` 渲染。
    """
    resolved = dict(commands) if commands is not None else collect_cli_commands()
    if not resolved:
        return {}
    category_by_top = {command_name: group_label for group_label, names in _CLI_GROUP_ORDER for command_name in names}
    by_group: dict[str, list[dict[str, str]]] = {}
    for full_path, info in resolved.items():
        parts = full_path.split(" ", 1)
        top = parts[0]
        subcommand = parts[1] if len(parts) > 1 else ""
        entry = {
            "command": full_path,
            "subcommand": subcommand,
            "group": category_by_top.get(top, ""),
            "summary": str(info.get("summary") or ""),
            "usage": str(info.get("usage") or f"akaribot {full_path}"),
        }
        by_group.setdefault(top, []).append(entry)
    top_summaries = _collect_top_level_summaries(by_group)
    overview: list[dict[str, str]] = []
    seen_tops: set[str] = set()
    for group_label, names in _CLI_GROUP_ORDER:
        for top in names:
            if top not in by_group and top not in top_summaries:
                continue
            seen_tops.add(top)
            overview.append(
                {
                    "command": top,
                    "subcommand": "",
                    "group": group_label,
                    "summary": top_summaries.get(top, ""),
                    "usage": f"akaribot {top}",
                }
            )
    for top in by_group:
        if top in seen_tops:
            continue
        overview.append(
            {
                "command": top,
                "subcommand": "",
                "group": "其他",
                "summary": top_summaries.get(top, ""),
                "usage": f"akaribot {top}",
            }
        )
    by_group["*"] = overview
    return by_group


def collect_cli_facts(locale: str = "zh_cn") -> dict[str, dict[str, Any]]:
    """采集 CLI 与 TUI 的 5 组结构化文档清单。

    :param locale: 目标语言标识，支持 BCP-47 或下划线形式，默认 ``zh_cn``。
    :return: 以固定点号 ``source_id`` 为键的 ``FactDataset`` 映射，覆盖
        ``cli.env_vars``、``cli.exit_codes``、``tui.pages``、``tui.global_bindings`` 与 ``tui.key_syntax``。
    """
    tag = normalize_locale_tag(locale)
    stamp = _path_stamps(
        (
            _TUI_APP_PATH,
            _TUI_GRAPHICS_PATH,
            _NEW_COMMAND_PATH,
            *_locale_candidates(tag),
        )
    )
    cached = _CLI_FACTS_CACHE.get(tag)
    if cached is not None and cached[0] == stamp:
        return copy.deepcopy(cached[1])
    messages = _load_cli_locale(tag)
    result = {
        "cli.env_vars": _collect_env_vars_dataset(),
        "cli.exit_codes": _collect_exit_codes_dataset(),
        "tui.pages": _collect_tui_pages_dataset(messages),
        "tui.global_bindings": _collect_tui_global_bindings_dataset(messages),
        "tui.key_syntax": _collect_tui_key_syntax_dataset(),
    }
    _CLI_FACTS_CACHE[tag] = (stamp, copy.deepcopy(result))
    return result


def _cli_command_cache_key() -> tuple[Any, Any, Any]:
    import typer.main

    from akaribot.cli.main import app

    return (_root_click_command, typer.main.get_command, app)


def _root_click_command() -> Any:
    import typer.main

    from akaribot.cli.main import app

    return typer.main.get_command(app)


def _collect_top_level_summaries(by_group: Mapping[str, Sequence[Mapping[str, str]]]) -> dict[str, str]:
    global _TOP_SUMMARIES_CACHE
    summaries: dict[str, str] = {}
    try:
        key = _cli_command_cache_key()
        if _TOP_SUMMARIES_CACHE is not None and _TOP_SUMMARIES_CACHE[:3] == key:
            summaries = dict(_TOP_SUMMARIES_CACHE[3])
        else:
            root = _root_click_command()
            children = getattr(root, "commands", None)
            if isinstance(children, Mapping):
                for name, child in children.items():
                    if getattr(child, "hidden", False):
                        continue
                    summaries[str(name)] = _summary(child)
            _TOP_SUMMARIES_CACHE = (*key, dict(summaries))
    except Exception:
        pass
    for top, entries in by_group.items():
        if not summaries.get(top) and entries:
            summaries[top] = str(entries[0].get("summary") or "")
    return summaries


def _walk(command: Any, path: tuple[str, ...]) -> dict[str, dict[str, Any]]:
    children = getattr(command, "commands", None)
    is_group = isinstance(children, Mapping) and bool(children)
    if is_group and len(path) < MAX_PATH_DEPTH:
        entries: dict[str, dict[str, Any]] = {}
        for name, child in children.items():
            if getattr(child, "hidden", False):
                continue
            entries.update(_walk(child, (*path, str(name))))
        return entries
    if not path:
        # 根命令为单命令应用时以自身名称作为路径，确保同样生成条目。
        name = str(getattr(command, "name", "") or "")
        if not name:
            return {}
        path = (name,)
    joined = " ".join(path)
    return {joined: _command_entry(command, joined)}


def _command_entry(command: Any, path: str) -> dict[str, Any]:
    params = tuple(getattr(command, "params", ()) or ())
    return {
        "usage": _usage(command, path),
        "summary": _summary(command),
        "arguments": [_argument_entry(param) for param in params if _is_argument(param)],
        "options": [_option_entry(param) for param in params if _is_documented_option(param)],
    }


def _is_option(param: Any) -> bool:
    return bool(getattr(param, "opts", ())) and hasattr(param, "is_flag")


def _is_argument(param: Any) -> bool:
    return not _is_option(param) and hasattr(param, "name")


def _is_documented_option(param: Any) -> bool:
    names = getattr(param, "opts", ()) or ()
    return _is_option(param) and "--help" not in names


def _argument_entry(param: Any) -> dict[str, Any]:
    return {
        "name": str(getattr(param, "name", "") or ""),
        "required": bool(getattr(param, "required", False)),
    }


def _option_entry(param: Any) -> dict[str, Any]:
    primary = [str(name) for name in getattr(param, "opts", ()) or ()]
    secondary = [str(name) for name in getattr(param, "secondary_opts", ()) or ()]
    return {
        "names": [*primary, *(name for name in secondary if name not in primary)],
        "metavar": _metavar(param),
        "help": str(getattr(param, "help", "") or ""),
        "isFlag": bool(getattr(param, "is_flag", False)),
        "required": bool(getattr(param, "required", False)),
        "default": _default_text(getattr(param, "default", None)),
    }


def _metavar(param: Any) -> str:
    declared = getattr(param, "metavar", None)
    if isinstance(declared, str) and declared:
        return declared
    if getattr(param, "is_flag", False):
        return ""
    # click 8.2 起 make_metavar 必须传入上下文，此处回退使用类型名称，避免文档中占位符显示为空。
    kind = getattr(getattr(param, "type", None), "name", "")
    return str(kind).upper() if kind else ""


def _default_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _summary(command: Any) -> str:
    try:
        return str(command.get_short_help_str(limit=200))
    except TypeError:
        try:
            return str(command.get_short_help_str())
        except Exception:
            return ""
    except Exception:
        return ""


def _usage(command: Any, path: str) -> str:
    # 命令内置所属 click 的上下文类型，可避免依赖未在包内声明的 click。
    context_class = getattr(command, "context_class", None)
    if context_class is not None:
        try:
            rendered = str(context_class(command, info_name=path).get_usage())
            body = rendered.removeprefix("Usage: ").strip()
            if not getattr(command, "commands", None):
                # 仅通过 `callback` 注册的单命令子应用无下级命令，需要移除 click 默认拼接的子命令占位符。
                body = body.removesuffix("COMMAND [ARGS]...").strip()
            return f"akaribot {body}" if body else f"akaribot {path}"
        except Exception:
            pass
    return f"akaribot {path}"


def _locale_candidates(tag: str) -> tuple[Path, ...]:
    if tag == "zh_cn":
        return (_CLI_LOCALES_DIR / "zh_cn.json",)
    return (_CLI_LOCALES_DIR / "zh_cn.json", _CLI_LOCALES_DIR / f"{tag}.json")


def _path_stamps(paths: Sequence[Path]) -> tuple[tuple[Path, int, int], ...]:
    stamps: list[tuple[Path, int, int]] = []
    for path in paths:
        try:
            if not path.is_file():
                continue
            stat = path.stat()
        except OSError:
            continue
        stamps.append((path.resolve(), stat.st_mtime_ns, stat.st_size))
    return tuple(stamps)


def _load_cli_locale(locale: str) -> dict[str, str]:
    tag = normalize_locale_tag(locale)
    candidates = _locale_candidates(tag)
    stamp = _path_stamps(candidates)
    cached = _LOCALE_CACHE.get(tag)
    if cached is not None and cached[0] == stamp:
        return dict(cached[1])
    merged: dict[str, str] = {}
    for path in candidates:
        if not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        if isinstance(payload, Mapping):
            for key, value in payload.items():
                if isinstance(key, str) and isinstance(value, str):
                    merged[key] = value
    _LOCALE_CACHE[tag] = (stamp, dict(merged))
    return merged


def _read_string_constant(path: Path, name: str, default: str) -> str:
    tree = _parse_ast(path)
    if tree is None:
        return default
    for node in tree.body:
        target_name, value = _simple_assignment(node)
        if target_name == name and isinstance(value, ast.Constant) and isinstance(value.value, str):
            return value.value
    return default


def _collect_env_vars_dataset() -> dict[str, Any]:
    from akaribot.cli.docs_engine.config import BASE_ENV, PYODIDE_URL_ENV
    from akaribot.cli.docs_engine.theme import THEME_ENV
    from akaribot.cli.i18n import LOCALE_ENV
    from akaribot.cli.instance import INSTANCE_DIR_ENV, PYTHON_ENV
    from akaribot.cli.instances import HOME_ENV
    from akaribot.cli.invocation import CLI_BIN_ENV
    from akaribot.cli.venv import CACHE_DIR_ENV, UV_ENV_VAR

    template_dir_env = _read_string_constant(_NEW_COMMAND_PATH, "TEMPLATE_DIR_ENV", "AKARIBOT_TEMPLATE_DIR")
    tui_graphics_env = _read_string_constant(_TUI_GRAPHICS_PATH, "GRAPHICS_ENV_OVERRIDE", "AKARIBOT_TUI_GRAPHICS")
    rows = [
        {"name": INSTANCE_DIR_ENV, "description": "未传入 `--instance` 时的默认实例根目录（命令行参数优先）。"},
        {"name": HOME_ENV, "description": "本机实例注册表与界面偏好文件所在目录，默认为 `~/.akaribot`。"},
        {"name": PYTHON_ENV, "description": "非托管模式下启动实例子进程所用的 Python 解释器。"},
        {"name": CLI_BIN_ENV, "description": "TUI 调用 CLI 时使用的可执行文件路径（打包产物可据此指向二进制文件）。"},
        {"name": "VISUAL / EDITOR", "description": "`config open` 打开配置文件时按此顺序选择的外部编辑器。"},
        {"name": LOCALE_ENV, "description": "界面与提示文案默认语言，优先级低于 `--lang`。"},
        {"name": UV_ENV_VAR, "description": "覆盖包安装与虚拟环境管理调用的 `uv` 可执行文件路径。"},
        {"name": CACHE_DIR_ENV, "description": "覆盖包索引缓存目录，默认为 `~/.cache/akaribot`。"},
        {"name": BASE_ENV, "description": "覆盖文档站点部署基础路径，优先级高于 `docs.toml` 的 `[site].base`。"},
        {"name": THEME_ENV, "description": "覆盖文档站点主题来源，优先级高于 `docs.toml` 的 `[theme].source`。"},
        {"name": PYODIDE_URL_ENV, "description": "覆盖像素动画预览使用的 Pyodide 镜像基础地址。"},
        {"name": template_dir_env, "description": "覆盖 `new` 命令查找脚手架模板的目录。"},
        {"name": tui_graphics_env, "description": "覆盖终端界面原生图像协议的自动探测结果。"},
    ]
    return {
        "columns": [
            {"key": "name", "label": "变量", "code": True},
            {"key": "description", "label": "作用"},
        ],
        "rows": rows,
        "labelKey": "name",
        "codeLabel": True,
    }


def _collect_exit_codes_dataset() -> dict[str, Any]:
    from akaribot.cli.main import NO_COMMAND_EXIT_CODE

    rows = [
        {"code": "0", "description": "命令执行成功（`doctor` 存在告警且未指定 `--strict` 时同样返回 `0`）。"},
        {"code": "1", "description": "命令执行失败（参数无效、实例不存在、配置或子进程错误等）。"},
        {"code": str(NO_COMMAND_EXIT_CODE), "description": "命令行用法错误，或在非交互终端下未指定子命令。"},
    ]
    return {
        "columns": [
            {"key": "code", "label": "退出码", "code": True},
            {"key": "description", "label": "含义"},
        ],
        "rows": rows,
        "labelKey": "code",
        "codeLabel": True,
    }


def _collect_tui_pages_dataset(messages: Mapping[str, str]) -> dict[str, Any]:
    tree = _parse_ast(_TUI_APP_PATH)
    page_titles: dict[str, str] = {}
    nav_groups: list[tuple[str, list[str]]] = []
    page_blurbs: dict[str, str] = {}
    if tree is not None:
        for node in tree.body:
            target_name, value = _simple_assignment(node)
            if target_name == "PAGES" and isinstance(value, (ast.Tuple, ast.List)):
                for item in value.elts:
                    if isinstance(item, (ast.Tuple, ast.List)) and len(item.elts) >= 2:
                        page_key = _str_literal(item.elts[0])
                        title_key = _str_literal(item.elts[1])
                        if page_key and title_key:
                            page_titles[page_key] = title_key
            elif target_name == "NAV_GROUPS" and isinstance(value, (ast.Tuple, ast.List)):
                for item in value.elts:
                    if isinstance(item, (ast.Tuple, ast.List)) and len(item.elts) >= 2:
                        group_key = _str_literal(item.elts[0])
                        members = _str_list(item.elts[1])
                        if group_key and members:
                            nav_groups.append((group_key, members))
            elif target_name == "PAGE_BLURB" and isinstance(value, ast.Dict):
                for key_node, val_node in zip(value.keys, value.values, strict=False):
                    page_key = _str_literal(key_node)
                    blurb_key = _str_literal(val_node)
                    if page_key and blurb_key:
                        page_blurbs[page_key] = blurb_key
    rows: list[dict[str, str]] = []
    for group_key, members in nav_groups:
        group_label = messages.get(group_key, group_key)
        for page_key in members:
            title_key = page_titles.get(page_key, "")
            blurb_key = page_blurbs.get(page_key, "")
            rows.append(
                {
                    "group": group_label,
                    "page": messages.get(title_key, page_key),
                    "description": messages.get(blurb_key, ""),
                }
            )
    return {
        "columns": [
            {"key": "group", "label": "分组"},
            {"key": "page", "label": "页面"},
            {"key": "description", "label": "用途"},
        ],
        "rows": rows,
        "labelKey": "page",
        "codeLabel": False,
    }


def _collect_tui_global_bindings_dataset(messages: Mapping[str, str]) -> dict[str, Any]:
    tree = _parse_ast(_TUI_APP_PATH)
    raw_bindings: list[tuple[str, str, str]] = []
    if tree is not None:
        class_nodes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
        # 先收录应用级全局快捷键，再补充侧边栏导航列表的分组折叠键位。
        for class_name in ("TuiApp", "_NavList"):
            class_node = class_nodes.get(class_name)
            if class_node is None:
                continue
            raw_bindings.extend(_extract_class_bindings(class_node))
    grouped: list[tuple[str, list[str], str]] = []
    index_by_action: dict[str, int] = {}
    for key_raw, action, label_key in raw_bindings:
        formatted = _format_binding_key(key_raw)
        action_text = messages.get(label_key, label_key)
        existing = index_by_action.get(action)
        if existing is not None:
            keys_list = grouped[existing][1]
            if formatted not in keys_list:
                keys_list.append(formatted)
        else:
            index_by_action[action] = len(grouped)
            grouped.append((action, [formatted], action_text))
    rows = [{"keys": " / ".join(keys_list), "action": action_text} for _action, keys_list, action_text in grouped]
    return {
        "columns": [
            {"key": "keys", "label": "键", "code": True},
            {"key": "action", "label": "操作"},
        ],
        "rows": rows,
        "labelKey": "keys",
        "codeLabel": True,
    }


def _collect_tui_key_syntax_dataset() -> dict[str, Any]:
    return {
        "columns": [
            {"key": "semantic", "label": "语义"},
            {"key": "keys", "label": "键", "code": True},
        ],
        "rows": [{"semantic": semantic, "keys": keys} for semantic, keys in _TUI_KEY_SYNTAX_ROWS],
        "labelKey": "keys",
        "codeLabel": True,
    }


def _parse_ast(path: Path) -> ast.Module | None:
    if not path.is_file():
        return None
    try:
        stat = path.stat()
        resolved = path.resolve()
    except OSError:
        return None
    cached = _AST_CACHE.get(resolved)
    if cached is not None and cached[0] == stat.st_mtime_ns and cached[1] == stat.st_size:
        return cached[2]
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeDecodeError, SyntaxError):
        return None
    _AST_CACHE[resolved] = (stat.st_mtime_ns, stat.st_size, tree)
    return tree


def _simple_assignment(node: ast.stmt) -> tuple[str, ast.expr | None]:
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id, node.value
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id, node.value
    return "", None


def _str_literal(node: ast.expr | None) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return ""


def _str_list(node: ast.expr | None) -> list[str]:
    if not isinstance(node, (ast.Tuple, ast.List)):
        return []
    result: list[str] = []
    for item in node.elts:
        value = _str_literal(item)
        if value:
            result.append(value)
    return result


def _extract_class_bindings(class_node: ast.ClassDef) -> list[tuple[str, str, str]]:
    bindings: list[tuple[str, str, str]] = []
    for stmt in class_node.body:
        target_name, value = _simple_assignment(stmt)
        if target_name != "BINDINGS" or value is None:
            continue
        if isinstance(value, ast.Call):
            items: Sequence[ast.expr] = value.args
        elif isinstance(value, (ast.Tuple, ast.List)):
            items = value.elts
        else:
            continue
        for item in items:
            if not isinstance(item, (ast.Tuple, ast.List)) or len(item.elts) < 3:
                continue
            key_raw = _str_literal(item.elts[0])
            action = _str_literal(item.elts[1])
            label_key = _extract_i18n_key(item.elts[2])
            if key_raw and action:
                bindings.append((key_raw, action, label_key))
    return bindings


def _extract_i18n_key(node: ast.expr) -> str:
    literal = _str_literal(node)
    if literal:
        return literal
    if isinstance(node, ast.Call) and node.args:
        return _str_literal(node.args[0])
    return ""


def _format_binding_key(raw: str) -> str:
    parts = [part.strip() for part in raw.split("+") if part.strip()]
    if not parts:
        return raw
    formatted: list[str] = []
    has_modifier = len(parts) > 1
    for index, part in enumerate(parts):
        lower = part.lower()
        if lower in {"ctrl", "alt", "shift", "meta"} and index < len(parts) - 1:
            formatted.append(lower.capitalize())
            continue
        if lower in _TUI_KEY_DISPLAY:
            formatted.append(_TUI_KEY_DISPLAY[lower])
            continue
        if len(lower) >= 2 and lower.startswith("f") and lower[1:].isdigit():
            formatted.append(lower.upper())
            continue
        if has_modifier and len(part) == 1 and part.isalpha():
            formatted.append(part.upper())
            continue
        formatted.append(part)
    return "+".join(formatted)
