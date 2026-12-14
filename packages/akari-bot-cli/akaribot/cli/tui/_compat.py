"""Textual 兼容接口、终端宽度计算与公共控件。

TUI 的其他模块通过本模块使用 Textual 和 Rich。
"""

from __future__ import annotations

import asyncio
import importlib
import importlib.resources
import logging
import os
import sys
import time
from collections.abc import AsyncIterator, Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import asynccontextmanager
from typing import Any

from rich.cells import cell_len, chop_cells, get_character_cell_size
from rich.markup import escape as _rich_escape
from rich.text import Text
from textual import events, on, work
import functools

from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.css.stylesheet import Stylesheet
from textual.pilot import Pilot
from textual.reactive import reactive
from textual.css.query import NoMatches
from textual.keys import format_key
from textual.screen import Screen
from textual.theme import Theme
from textual.worker import WorkerFailed
from textual.widget import Widget
from textual.widgets import Button, Checkbox, Footer, Header, Input, Label, ListItem, ListView, ProgressBar, Static

from akaribot.cli import i18n

_logger = logging.getLogger(__name__)

__all__ = [
    "AKARI_DARK_PALETTE",
    "AKARI_LIGHT_PALETTE",
    "AKARI_THEME_DARK",
    "AKARI_THEME_LIGHT",
    "App",
    "Binding",
    "BindingType",
    "Button",
    "Checkbox",
    "ComposeResult",
    "Footer",
    "Header",
    "Horizontal",
    "Input",
    "KEY_ALIASES",
    "Label",
    "ListItem",
    "ListView",
    "LogToggle",
    "NoMatches",
    "Pilot",
    "ProgressBar",
    "RenderGuard",
    "Screen",
    "Static",
    "StatusLogMixin",
    "Stylesheet",
    "TEXTUAL_PIN",
    "TerminalCapability",
    "Vertical",
    "VerticalScroll",
    "Widget",
    "TextPromptScreen",
    "PickTextScreen",
    "align_rows",
    "CONFIRM_DEBOUNCE_SECONDS",
    "PendingConfirm",
    "ButtonFlow",
    "HelpScreen",
    "ask_choice",
    "ask_pick",
    "ask_pick_text",
    "button_width",
    "guard_renders",
    "mounted",
    "ask_text",
    "app_test",
    "bind",
    "bindings",
    "key_display",
    "key_hint",
    "build_theme",
    "cell_width",
    "check_textual_version",
    "column_width",
    "display_width",
    "events",
    "fit_cells",
    "focus_first",
    "focus_now",
    "highlight_row",
    "highlighted_index",
    "rebuild_rows",
    "install_akari_themes",
    "is_interactive_terminal",
    "load_stylesheet",
    "notify",
    "on",
    "pad_cells",
    "plain_text",
    "pop_screen",
    "show_help",
    "progress_phase",
    "push_screen",
    "reactive",
    "read_resource_text",
    "resource_inventory",
    "run_app",
    "set_text_selection",
    "status_log_css",
    "textual_version",
    "toggle_akari_theme",
    "truncate_cells",
    "wait_for_idle",
    "widget_cells",
    "work",
]

TEXTUAL_PIN = "8.2.8"
"""与 ``pyproject.toml`` 中 ``textual==8.2.8`` 一致的期望版本。

兼容接口以此版本为依据，版本不匹配时自检报告错误。
"""

KEY_ALIASES = {
    "solidus": "slash",
    "forward_slash": "slash",
    "esc": "escape",
    "return": "enter",
}
"""键名别名表。

Textual 的键名以 ``slash`` 表示 ``/``；绑定时将 Unicode 名称等别名统一为该键名。
"""


def textual_version() -> str:
    """返回运行时 Textual 版本号。"""
    module = importlib.import_module("textual")
    return str(getattr(module, "__version__", "unknown"))


def check_textual_version(pin: str = TEXTUAL_PIN) -> tuple[bool, str]:
    """检查运行时 Textual 版本是否符合依赖约束。

    :param pin: 要求的版本。
    :return: 版本是否匹配及检查结果说明。
    """
    found = textual_version()
    return found == pin, i18n.t("cli.tui.selfcheck.textual_version", pin=pin, found=found)


# region 宽度计算（中文宽字符对齐）

# 码点数量与终端列宽不同。宽度计算使用与 Textual 一致的 rich.cells。


def cell_width(char: str) -> int:
    """返回单个字符占用的终端列数。"""
    return get_character_cell_size(char)


def display_width(text: str) -> int:
    """返回字符串占用的终端列数，中文与 emoji 按 2 列计算。"""
    return cell_len(text)


def truncate_cells(text: str, width: int, ellipsis: str = "…") -> str:
    """按终端列宽截断，保持宽字符完整。被截断时补省略号。

    :param text: 原始文本。
    :param width: 可用的终端列数，小于等于 0 时返回空字符串。
    :param ellipsis: 截断标记，默认省略号占 1 列。
    :return: 显示宽度不超过 ``width`` 的文本。
    """
    if width <= 0:
        return ""
    if display_width(text) <= width:
        return text
    mark_width = display_width(ellipsis)
    keep = width if mark_width > width else width - mark_width
    head = ""
    if keep > 0:
        chunk = "".join(chop_cells(text, keep)[:1])
        head = chunk if display_width(chunk) <= keep else chunk[:-1]
    return f"{head}{ellipsis}" if 0 < mark_width <= width else head


def pad_cells(text: str, width: int, align: str = "left") -> str:
    """按终端列宽补空格。

    :param text: 原始文本，超宽时不截断，由调用方确定是否先通过 :func:`truncate_cells` 截断。
    :param width: 目标终端列数。
    :param align: ``left`` / ``right`` / ``center``。
    :return: 补齐到 ``width`` 列的文本。
    """
    padding = width - display_width(text)
    if padding <= 0:
        return text
    if align == "right":
        return " " * padding + text
    if align == "center":
        left = padding // 2
        return " " * left + text + " " * (padding - left)
    return text + " " * padding


def fit_cells(text: str, width: int, align: str = "left", ellipsis: str = "…") -> str:
    """先按列宽截断再补齐，用于定宽列。"""
    return pad_cells(truncate_cells(text, width, ellipsis), width, align)


def column_width(values: Iterable[str]) -> int:
    """返回一组文本的最大显示宽度，用于确定列宽。"""
    return max((display_width(value) for value in values), default=0)


def align_rows(rows: Sequence[tuple[str, str]], gap: int = 2, align: str = "left") -> list[str]:
    """将两列文本按显示宽度对齐。

    :param rows: 二元组序列——左列（标签）与右列（值）。
    :param gap: 两列之间的空格数。
    :param align: 左列对齐方式。
    :return: 每行一条、左列已补齐的文本。
    """
    label_width = column_width(label for label, _ in rows)
    return [f"{pad_cells(label, label_width, align)}{' ' * gap}{value}" for label, value in rows]


# endregion


# region 包内资源与样式表。

# 冻结环境中的源文件路径不可用，样式表通过包内资源读取。资源缺失时使用内联样式。


def read_resource_text(package: str, resource: str) -> str | None:
    """读取包内文本资源。

    :param package: 包名，如 ``akaribot.cli.tui``。
    :param resource: 包内相对路径，如 ``app.tcss``。
    :return: 资源文本。资源缺失或当前打包形态不提供可读资源时返回 ``None``。
    """
    try:
        target = importlib.resources.files(package).joinpath(resource)
    except (ImportError, ModuleNotFoundError, TypeError):
        return None
    try:
        if not target.is_file():
            return None
        return target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError, ValueError):
        return None


def resource_inventory(package: str) -> list[str]:
    """列出包内可读资源名称，供自检报告打包产物的资源可达性。"""
    try:
        entries = importlib.resources.files(package).iterdir()
    except (ImportError, ModuleNotFoundError, OSError, TypeError):
        return []
    names: list[str] = []
    for entry in entries:
        try:
            names.append(entry.name)
        except (AttributeError, OSError):
            continue
    return sorted(names)


def load_stylesheet(package: str, resource: str, fallback: str) -> tuple[str, str]:
    """加载样式表文本，优先包内资源，缺失时回退内联常量。

    :param package: 资源所在包。
    :param resource: 包内资源名。
    :param fallback: 内联样式表文本。
    :return: 二元组——样式表文本与来源说明（``resource:app.tcss`` 或 ``inline:app.py``）。
    """
    text = read_resource_text(package, resource)
    if text is None:
        return fallback, f"inline:{resource.replace('.tcss', '.py')}"
    return text, f"resource:{resource}"


def parse_stylesheet(css: str, path: str = "<tui>", app: App[Any] | None = None) -> Stylesheet:
    """解析样式表并校验主题变量。

    :param css: 样式表文本。
    :param path: 错误信息中的文件名。
    :param app: 提供主题变量的应用实例。
    :return: 解析后的样式表。
    """
    sheet = Stylesheet(variables=app.get_css_variables() if app is not None else None)
    sheet.add_source(css, read_from=("tui", path))
    sheet.parse()
    return sheet


# endregion


# region 品牌主题。

# 调色板取自品牌立绘 character_marked.png，并分别适配深色与浅色背景。
AKARI_THEME_DARK = "akari-dark"
AKARI_THEME_LIGHT = "akari-light"

AKARI_DARK_PALETTE: dict[str, str] = {
    "primary": "#d69cdd",
    "secondary": "#f5b8e0",
    "accent": "#fbc1ed",
    "foreground": "#f7e5fa",
    "background": "#17101a",
    "surface": "#221726",
    "panel": "#2c1e31",
    "success": "#9ed7a6",
    "warning": "#f2c48a",
    "error": "#f2809b",
}
AKARI_LIGHT_PALETTE: dict[str, str] = {
    "primary": "#8e4f9e",
    "secondary": "#b361a8",
    "accent": "#c2499e",
    "foreground": "#3a2438",
    "background": "#fdfbf5",
    "surface": "#f9e6f6",
    "panel": "#f2d3fd",
    "success": "#2f7d4f",
    "warning": "#8a5a12",
    "error": "#b3324f",
}


def build_theme(name: str, palette: Mapping[str, str], *, dark: bool) -> Theme:
    """按调色板构造主题对象。

    :param name: 主题名。
    :param palette: 颜色映射，键同 :class:`~textual.theme.Theme` 的字段名称。
    :param dark: 是否为深色主题。
    :return: 主题对象。
    """
    return Theme(name=name, dark=dark, **palette)


def install_akari_themes(app: App[Any], *, dark: bool = True) -> str:
    """注册品牌主题并激活其中一个。

    :param app: 应用实例。
    :param dark: 设为 True 时激活深色版，否则激活浅色版。
    :return: 激活的主题名。
    """
    app.register_theme(build_theme(AKARI_THEME_DARK, AKARI_DARK_PALETTE, dark=True))
    app.register_theme(build_theme(AKARI_THEME_LIGHT, AKARI_LIGHT_PALETTE, dark=False))
    chosen = AKARI_THEME_DARK if dark else AKARI_THEME_LIGHT
    app.theme = chosen
    return chosen


def toggle_akari_theme(app: App[Any]) -> str:
    """在品牌深色与浅色主题之间切换。

    :param app: 应用实例。
    :return: 切换后的主题名。
    """
    chosen = AKARI_THEME_LIGHT if app.theme == AKARI_THEME_DARK else AKARI_THEME_DARK
    app.theme = chosen
    return chosen


# endregion


# region 应用、键位与消息。


def bind(key: str, action: str, description: str, *, show: bool = True) -> BindingType:
    """构造快捷键绑定并规范键名。

    :param key: 键名，如 ``q``、``ctrl+r``。
    :param action: 对应的动作名。
    :param description: 快捷键说明。
    :param show: 是否在页脚显示。
    :return: Textual 绑定对象。
    """
    return Binding(KEY_ALIASES.get(key, key), action, description, show=show)


def key_display(key: str) -> str:
    """记录用户按键并识别连续触发，用于防止模态框重复弹出。"""
    modifiers, name = Binding(KEY_ALIASES.get(key, key), "", "").parse_key()
    name = format_key(name)
    if "ctrl" in modifiers:
        modifiers.remove("ctrl")
        name = f"^{name}"
    return "+".join([*modifiers, name])


def key_hint(label: str, key: str) -> str:
    """在按钮文本后附带快捷键提示，如“安装 i”。"""
    return f"{label} {key_display(key)}"


def bindings(*items: tuple[str, str, str] | tuple[str, str, str, bool]) -> list[BindingType]:
    """批量构造快捷键绑定。

    :param items: 三元组 ``(key, action, description)`` 或含 ``show`` 的四元组。
    :return: 绑定列表。``show=False`` 的快捷键不在页脚显示。
    """
    result: list[BindingType] = []
    for item in items:
        key, action, description, *rest = item
        result.append(bind(key, action, description, show=rest[0] if rest else True))
    return result


# 双击与键盘连续触发可能重复发起同一请求，防抖窗口用于防止确认框重复打开。
CONFIRM_DEBOUNCE_SECONDS = 0.4


class PendingConfirm:
    """确认请求的防抖记录。

    同一目标在防抖窗口内仅接受一次请求。切换页面、刷新或选择变化时应清除记录。
    """

    # 允许测试调整防抖窗口，避免依赖固定的实际等待时间。
    debounce: float = CONFIRM_DEBOUNCE_SECONDS

    def __init__(self) -> None:
        self.key = ""
        self.at = 0.0

    def accept(self, key: str, *, now: float | None = None) -> bool:
        """判断是否接受确认请求。

        :param key: 操作目标标识。
        :param now: 当前时间，默认使用单调时钟。
        :return: 是否可打开确认框。
        """
        moment = time.monotonic() if now is None else now
        if self.key == key and moment - self.at < self.debounce:
            return False
        self.key = key
        self.at = moment
        return True

    def reset(self) -> None:
        """清除防抖记录。"""
        self.key = ""
        self.at = 0.0


def rebuild_rows(list_view: ListView, labels: Sequence[str], index: int | None) -> None:
    """重建列表条目并把高亮落到 ``index`` 行。

    页面直接连续调用 ``clear()``、``extend()`` 并设置 ``index`` 存在时序问题，因为 ``clear()`` 的移除是异步的，
    未等待完成即挂载新条目时，``ListView._nodes`` 中仍是待删除的旧条目，``index`` 的赋值会落在旧行上，
    移除完成后的新条目反而失去高亮。这里将三步放入 worker 顺序执行，
    并复用 :func:`highlight_row`。

    :param list_view: 目标列表。
    :param labels: 新的条目文本，按显示顺序。
    :param index: 要高亮的行下标。``None`` 表示不高亮。
    """
    list_view.run_worker(_rebuild_rows(list_view, labels, index), group="rebuild-rows", exclusive=True)


async def _rebuild_rows(list_view: ListView, labels: Sequence[str], index: int | None) -> None:
    if not mounted(list_view):
        return
    await list_view.clear()
    await list_view.extend(ListItem(Static(plain_text(label), markup=False)) for label in labels)
    highlight_row(list_view, index)


def highlight_row(list_view: ListView, index: int | None) -> None:
    """将高亮恢复到指定行，供重建列表之后调用。

    ``ListView`` 仅在 ``index`` 变化时更新高亮（``watch_index``）。页面重建列表（``clear()`` 之后
    ``extend()``）时新条目均无高亮，而重建后的下标常与重建前相同（刷新、重新扫描或内容变化），
    因此选中行不会自动高亮。此处明确设置目标条目的 ``highlighted`` 并同步 ``index``，下标越界时按未选中处理。

    :param list_view: 目标列表。
    :param index: 要高亮的行下标。``None`` 表示不高亮任何行。
    """
    items = [child for child in list_view.children if isinstance(child, ListItem)]
    if index is not None and not 0 <= index < len(items):
        index = None
    for position, item in enumerate(items):
        item.highlighted = position == index
    list_view.index = index


def highlighted_index(list_view: ListView) -> int | None:
    """返回当前高亮项索引，无高亮项时返回 ``None``。"""
    index = getattr(list_view, "index", None)
    return index if isinstance(index, int) and index >= 0 else None


async def wait_for_idle(app: App[Any], is_busy: Callable[[], bool], *, timeout: float = 30.0) -> bool:
    """等待后台任务与页面操作均完成。

    :param app: 应用实例。
    :param is_busy: 返回页面是否仍在处理操作。
    :param timeout: 最长等待秒数。
    :return: 是否在超时前进入空闲状态。
    """
    # 任务注册可能存在延迟，需要同时检查 worker 队列与页面忙碌状态。
    deadline = time.monotonic() + timeout
    while True:
        await app.workers.wait_for_complete()
        if not is_busy():
            return True
        if time.monotonic() >= deadline:
            return False
        await asyncio.sleep(0.02)


def focus_now(widget: Widget) -> bool:
    """同步设置控件焦点。

    :param widget: 目标控件。
    :return: 是否同步设置成功。失败时使用异步聚焦。
    """
    # 同步聚焦能够避免切换页面时 Textual 将焦点分配给隐藏页面。
    try:
        widget.screen.set_focus(widget)
    except Exception:  # noqa: BLE001 - 未挂载或 Textual 内部签名变动时回退至常规路径。
        widget.focus()
        return False
    return True


def focus_first(page: Widget, *selectors: str) -> bool:
    """聚焦首个可用的候选控件。无可用候选时聚焦页面容器。

    :param page: 页面控件。
    :param selectors: 按优先级排列的 CSS 选择器。
    :return: 是否聚焦候选控件。
    """
    # 空列表不可聚焦，需要保留后续候选与页面容器作为回退目标。
    for selector in selectors:
        try:
            widget = page.query_one(selector)
        except Exception:  # noqa: BLE001 - 跳过尚未装配的候选控件。
            continue
        if isinstance(widget, ListView) and len(widget) == 0:
            continue
        focus_now(widget)
        return True
    focus_now(page)
    return False


def plain_text(value: str, style: str | None = None) -> Text:
    """构造不解析标记的富文本。

    :param value: 原始文本。
    :param style: 可选的 Rich 样式名。
    :return: 可用于 ``Static.update`` 的文本对象。
    """
    return Text(value, style=style)


def escape_markup(value: str) -> str:
    """转义文本中的标记字符，仅在确实需要拼接标记时使用。"""
    return _rich_escape(value)


def notify(app: App[Any], message: str, *, severity: str = "information", title: str = "") -> None:
    """显示通知提示。未挂载或不支持通知时直接返回。"""
    notify_fn = getattr(app, "notify", None)
    if notify_fn is None:
        return
    try:
        notify_fn(message, title=title, severity=severity)
    except Exception:  # noqa: BLE001 - 通知失败不应中断界面操作。
        return


def push_screen(app: App[Any], screen: Screen[Any] | str, callback: Callable[[Any], None] | None = None) -> Any:
    """打开页面，并通过可选回调传递关闭结果。"""
    if callback is None:
        return app.push_screen(screen)
    return app.push_screen(screen, callback)


class TextPromptScreen(Screen[str | None]):
    """单行文本输入的模态框，按 Enter 键或“确认”提交，“取消”或 Esc 返回 ``None``。

    :param title: 标题。
    :param hint: 操作后果说明。
    :param confirm_label: 确认按钮文字。
    :param cancel_label: 取消按钮文字。
    :param placeholder: 输入框占位符。
    :param initial: 输入框初始值。
    """

    DEFAULT_CSS = """
    TextPromptScreen {
        align: center middle;
    }
    TextPromptScreen #prompt-box {
        width: 72;
        max-width: 90%;
        height: auto;
        max-height: 90%;
        border: round $primary;
        background: $surface;
        padding: 1 1;
    }
    TextPromptScreen #prompt-title {
        text-style: bold;
    }
    TextPromptScreen #prompt-hint {
        color: $text-muted;
    }
    TextPromptScreen #prompt-description {
        height: 1fr;
        min-height: 1;
        overflow-x: hidden;
    }
    TextPromptScreen #prompt-actions {
        height: auto;
    }
    """

    def __init__(
        self,
        *,
        title: str,
        hint: str = "",
        confirm_label: str,
        cancel_label: str,
        placeholder: str = "",
        initial: str = "",
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.prompt_title = title
        self.prompt_hint = hint
        self.placeholder = placeholder
        self.initial = initial
        self.confirm_label = confirm_label
        self.cancel_label = cancel_label

    def compose(self) -> ComposeResult:
        """装配输入框与确认及取消按钮。"""
        with Vertical(id="prompt-box"):
            with VerticalScroll(id="prompt-description"):
                yield Static(plain_text(self.prompt_title), id="prompt-title", markup=False)
                if self.prompt_hint:
                    yield Static(plain_text(self.prompt_hint), id="prompt-hint", markup=False)
            yield Input(value=self.initial, placeholder=self.placeholder, id="prompt-input")
            yield ButtonFlow(
                ("prompt-confirm", self.confirm_label, "primary"),
                ("prompt-cancel", self.cancel_label),
                id="prompt-actions",
            )

    def on_mount(self) -> None:
        """打开时立即聚焦输入框。"""
        focus_now(self.query_one("#prompt-input", Input))
        self.call_after_refresh(_fit_dialog, self, "prompt", 3)

    def on_resize(self, event: events.Resize) -> None:
        self.call_after_refresh(_fit_dialog, self, "prompt", 3)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """按 Enter 键提交。"""
        self._submit()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """点击按钮执行提交或取消。"""
        if event.button.id == "prompt-confirm":
            self._submit()
        elif event.button.id == "prompt-cancel":
            self.dismiss(None)

    def key_escape(self) -> None:
        """按 Esc 键取消。"""
        self.dismiss(None)

    def _submit(self) -> None:
        value = self.query_one("#prompt-input", Input).value.strip()
        self.dismiss(value or None)


def ask_text(
    app: App[Any],
    *,
    title: str,
    confirm_label: str,
    cancel_label: str,
    hint: str = "",
    placeholder: str = "",
    initial: str = "",
    callback: Callable[[str | None], None],
) -> None:
    """打开单行输入框，通过回调返回输入值。取消时返回 ``None``。"""
    screen = TextPromptScreen(
        title=title,
        hint=hint,
        confirm_label=confirm_label,
        cancel_label=cancel_label,
        placeholder=placeholder,
        initial=initial,
    )
    push_screen(app, screen, callback)


class ChoiceScreen(Screen[str | None]):
    """多选一的模态框，每个选项对应一个按钮，Esc 或“取消”返回 ``None``。

    :param title: 标题。
    :param hint: 选项说明。
    :param options: ``(取值, 按钮文字)`` 列表，按传入顺序排列。
    :param cancel_label: 取消按钮文字。
    """

    DEFAULT_CSS = """
    ChoiceScreen {
        align: center middle;
    }
    ChoiceScreen #choice-box {
        width: 72;
        max-width: 90%;
        height: auto;
        max-height: 90%;
        border: round $primary;
        background: $surface;
        padding: 1 1;
    }
    ChoiceScreen #choice-title {
        text-style: bold;
    }
    ChoiceScreen #choice-hint {
        color: $text-muted;
    }
    ChoiceScreen #choice-description {
        height: 1fr;
        min-height: 1;
        overflow-x: hidden;
    }
    ChoiceScreen #choice-actions {
        height: auto;
    }
    """

    def __init__(
        self,
        *,
        title: str,
        options: Sequence[tuple[str, str]],
        cancel_label: str,
        hint: str = "",
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.choice_title = title
        self.choice_hint = hint
        self.options = tuple(options)
        self.cancel_label = cancel_label

    def compose(self) -> ComposeResult:
        """装配标题、说明及各选项对应的按钮。"""
        with Vertical(id="choice-box"):
            with VerticalScroll(id="choice-description"):
                yield Static(plain_text(self.choice_title), id="choice-title", markup=False)
                if self.choice_hint:
                    yield Static(plain_text(self.choice_hint), id="choice-hint", markup=False)
            yield ButtonFlow(
                *(
                    (f"choice-{index}", label, "primary" if index == 0 else "default")
                    for index, (_, label) in enumerate(self.options)
                ),
                ("choice-cancel", self.cancel_label),
                id="choice-actions",
            )

    def on_mount(self) -> None:
        """聚焦首个选项。无选项时聚焦取消按钮。"""
        if self.options:
            focus_now(self.query_one("#choice-0", Button))
        else:
            focus_now(self.query_one("#choice-cancel", Button))
        self.call_after_refresh(_fit_dialog, self, "choice")

    def on_resize(self, event: events.Resize) -> None:
        self.call_after_refresh(_fit_dialog, self, "choice")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """返回选项值。取消按钮返回 ``None``。"""
        button_id = event.button.id or ""
        if button_id == "choice-cancel":
            self.dismiss(None)
            return
        if button_id.startswith("choice-"):
            index = int(button_id.removeprefix("choice-"))
            if 0 <= index < len(self.options):
                self.dismiss(self.options[index][0])

    def on_key(self, event: events.Key) -> None:
        """按数字键 1–9 直接选择对应选项。"""
        if len(event.key) == 1 and "1" <= event.key <= "9":
            index = int(event.key) - 1
            if 0 <= index < len(self.options):
                event.stop()
                event.prevent_default()
                self.dismiss(self.options[index][0])

    def key_escape(self) -> None:
        """按 Esc 键取消。"""
        self.dismiss(None)


def ask_choice(
    app: App[Any],
    *,
    title: str,
    options: Sequence[tuple[str, str]],
    cancel_label: str,
    callback: Callable[[str | None], None],
    hint: str = "",
) -> None:
    """弹出多选一模态框，将所选取的取值传递给回调函数。取消时返回 ``None``。"""
    push_screen(app, ChoiceScreen(title=title, options=options, cancel_label=cancel_label, hint=hint), callback)


class _PickList(ListView):
    # 回车提交对话框。单击仅移动高亮，避免因误点击而直接执行。
    BINDINGS = [Binding("enter", "submit_pick", show=False)]

    def action_submit_pick(self) -> None:
        """提交所在对话框的键位动作。"""
        screen = self.screen
        if isinstance(screen, PickTextScreen):
            screen.submit()


class PickTextScreen(Screen[tuple[str, str] | None]):
    """列表选一项并输入一行文本的模态框，确认返回 ``(取值, 文本)``，Esc 或“取消”返回 ``None``。

    输入框获得焦点时 ``↑`` / ``↓`` 仍可移动列表高亮，便于边输入边切换选项。``with_input`` 为 ``False`` 时仅选择不输入，
    文本恒为空字符串。

    :param title: 标题。
    :param hint: 操作说明。
    :param options: ``(取值, 显示文字)`` 列表，按传入顺序排列。
    :param confirm_label: 确认按钮文字。
    :param cancel_label: 取消按钮文字。
    :param placeholder: 输入框占位符。
    :param selected: 初始高亮的取值。不在选项中时高亮首项。
    :param validate: 接收取值与去除首尾空白的文本，返回错误说明。非空时显示在输入框下方且不关闭。
    :param with_input: 是否显示输入框。
    """

    LIST_ROWS = 6

    BINDINGS = [
        Binding("up", "move_pick(-1)", show=False),
        Binding("down", "move_pick(1)", show=False),
    ]

    DEFAULT_CSS = """
    PickTextScreen {
        align: center middle;
    }
    PickTextScreen #pick-box {
        width: 72;
        max-width: 90%;
        height: auto;
        max-height: 90%;
        border: round $primary;
        background: $surface;
        padding: 1 1;
    }
    PickTextScreen #pick-title {
        text-style: bold;
    }
    PickTextScreen #pick-hint {
        color: $text-muted;
    }
    PickTextScreen #pick-description {
        height: 1fr;
        min-height: 1;
        overflow-x: hidden;
    }
    PickTextScreen #pick-list {
        border: round $panel;
    }
    PickTextScreen #pick-list Static {
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    PickTextScreen #pick-error {
        height: auto;
        min-height: 1;
        color: $error;
    }
    PickTextScreen #pick-actions {
        height: auto;
    }
    """

    def __init__(
        self,
        *,
        title: str,
        options: Sequence[tuple[str, str]],
        confirm_label: str,
        cancel_label: str,
        hint: str = "",
        placeholder: str = "",
        selected: str = "",
        validate: Callable[[str, str], str] | None = None,
        with_input: bool = True,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.pick_title = title
        self.pick_hint = hint
        self.options = tuple(options)
        self.confirm_label = confirm_label
        self.cancel_label = cancel_label
        self.placeholder = placeholder
        self.selected = selected
        self.validate = validate
        self.with_input = with_input

    def compose(self) -> ComposeResult:
        """装配说明、选项列表、输入框、错误提示与两个按钮。"""
        values = [value for value, _ in self.options]
        initial = values.index(self.selected) if self.selected in values else 0
        with Vertical(id="pick-box"):
            with VerticalScroll(id="pick-description"):
                yield Static(plain_text(self.pick_title), id="pick-title", markup=False)
                if self.pick_hint:
                    yield Static(plain_text(self.pick_hint), id="pick-hint", markup=False)
            yield _PickList(
                *(ListItem(Static(plain_text(label), markup=False)) for _, label in self.options),
                initial_index=initial,
                id="pick-list",
            )
            if self.with_input:
                yield Input(placeholder=self.placeholder, id="pick-input")
            yield Static("", id="pick-error", markup=False)
            yield ButtonFlow(
                ("pick-confirm", self.confirm_label, "primary"),
                ("pick-cancel", self.cancel_label),
                id="pick-actions",
            )

    def on_mount(self) -> None:
        """限制列表高度，存在输入框时聚焦输入框，否则聚焦列表。"""
        self.query_one("#pick-list", ListView).styles.height = self._list_height()
        focus_now(self._entry())
        self.call_after_refresh(self._fit)

    def _entry(self) -> Widget:
        return self.query_one("#pick-input" if self.with_input else "#pick-list")

    def on_resize(self, event: events.Resize) -> None:
        self.call_after_refresh(self._fit)

    def _list_height(self) -> int:
        # 列表边框占两行。
        return min(max(len(self.options), 1), self.LIST_ROWS) + 2

    def _fit(self) -> None:
        if not self.is_mounted:
            return
        # 输入框占三行。错误提示在窄屏幕终端下可能折行，按实际内容计算高度。
        error = self.query_one("#pick-error", Static)
        width = max(self.query_one("#pick-box").content_region.width, 1)
        error_rows = max(error.get_content_height(self.size, self.size, width), 1)
        _fit_dialog(self, "pick", self._list_height() + (3 if self.with_input else 0) + error_rows)

    def action_move_pick(self, delta: int) -> None:
        """在输入框或按钮上移动列表高亮的键位动作。"""
        pick_list = self.query_one("#pick-list", ListView)
        if delta < 0:
            pick_list.action_cursor_up()
        else:
            pick_list.action_cursor_down()

    @on(ListView.Selected, "#pick-list")
    def _on_picked(self, event: ListView.Selected) -> None:
        # 单击选项后返回输入框继续输入。
        if self.with_input:
            focus_now(self._entry())

    def on_input_changed(self, event: Input.Changed) -> None:
        """修改输入内容时清除上一次的错误提示。"""
        error = self.query_one("#pick-error", Static)
        if str(error.content):
            error.update("")
            self.call_after_refresh(self._fit)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """按 Enter 键提交。"""
        self.submit()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """点击按钮执行提交或取消。"""
        if event.button.id == "pick-confirm":
            self.submit()
        elif event.button.id == "pick-cancel":
            self.dismiss(None)

    def key_escape(self) -> None:
        """按 Esc 键取消。"""
        self.dismiss(None)

    def submit(self) -> None:
        """校验并提交高亮项与输入文本。校验失败时显示原因且不关闭。"""
        index = highlighted_index(self.query_one("#pick-list", ListView))
        if index is None or index >= len(self.options):
            return
        value = self.options[index][0]
        text = self.query_one("#pick-input", Input).value.strip() if self.with_input else ""
        error = self.validate(value, text) if self.validate is not None else ""
        if error:
            self.query_one("#pick-error", Static).update(plain_text(error))
            focus_now(self._entry())
            self.call_after_refresh(self._fit)
            return
        self.dismiss((value, text))


def ask_pick_text(
    app: App[Any],
    *,
    title: str,
    options: Sequence[tuple[str, str]],
    confirm_label: str,
    cancel_label: str,
    callback: Callable[[tuple[str, str] | None], None],
    hint: str = "",
    placeholder: str = "",
    selected: str = "",
    validate: Callable[[str, str], str] | None = None,
) -> None:
    """弹出“选一项并输入文本”模态框，将 ``(取值, 文本)`` 传递给回调函数。取消时返回 ``None``。"""
    screen = PickTextScreen(
        title=title,
        options=options,
        confirm_label=confirm_label,
        cancel_label=cancel_label,
        hint=hint,
        placeholder=placeholder,
        selected=selected,
        validate=validate,
    )
    push_screen(app, screen, callback)


def ask_pick(
    app: App[Any],
    *,
    title: str,
    options: Sequence[tuple[str, str]],
    confirm_label: str,
    cancel_label: str,
    callback: Callable[[str | None], None],
    hint: str = "",
    selected: str = "",
) -> None:
    """弹出列表单选模态框，将所选取的取值传递给回调函数。取消时返回 ``None``。"""
    screen = PickTextScreen(
        title=title,
        options=options,
        confirm_label=confirm_label,
        cancel_label=cancel_label,
        hint=hint,
        selected=selected,
        with_input=False,
    )
    push_screen(app, screen, lambda result: callback(None if result is None else result[0]))


def _fit_dialog(screen: Screen[Any], prefix: str, input_height: int = 0) -> None:
    if not screen.is_mounted:
        return
    box = screen.query_one(f"#{prefix}-box")
    description = screen.query_one(f"#{prefix}-description")
    actions = screen.query_one(f"#{prefix}-actions", ButtonFlow)
    actions.relayout()
    buttons = list(actions.query(Button))
    rows = (len(buttons) + actions._columns - 1) // max(actions._columns, 1)
    action_height = rows * max((button.region.height for button in buttons), default=3)
    width = max(description.scrollable_content_region.width, 1)
    text_height = sum(child.get_content_height(description.size, screen.size, width) for child in description.children)
    desired = text_height + action_height + input_height + box.styles.gutter.height
    box.styles.height = min(desired, max(int(screen.size.height * 0.9), 1))


ButtonSpec = tuple[str, str] | tuple[str, str, str]


def mounted(widget: Widget) -> bool:
    """判断控件当前是否允许访问子控件。

    应用退出、控件正在移除或已卸载时返回 ``False``。首次挂载期间允许访问。
    """
    # Textual 先卸载子控件，父控件的 is_mounted 可能尚未更新。
    app = getattr(widget, "app", None)
    if bool(getattr(app, "_exit", False)) or not bool(getattr(app, "is_running", True)):
        return False
    if bool(getattr(widget, "_pruning", False)):
        return False
    if getattr(widget, "_tui_mounted_once", False) and not getattr(widget, "is_mounted", False):
        return False
    return True


class RenderGuard:
    """记录页面不可用时跳过的渲染次数及最近一次方法名。"""

    def __init__(self) -> None:
        self._skipped_renders = 0
        self._last_skipped_method = ""

    @property
    def skipped_renders(self) -> int:
        """因页面不可用而跳过的渲染次数。"""
        return self._skipped_renders

    @property
    def last_skipped_method(self) -> str:
        """最近一次因页面不可用而跳过的渲染方法名，未跳过时为空字符串。"""
        return self._last_skipped_method

    def _record_skip(self, method: str) -> None:
        self._skipped_renders += 1
        self._last_skipped_method = method


def guard_renders(page: Widget) -> None:
    """为页面渲染方法添加生命周期检查。

    页面不可用时跳过渲染并记录统计。页面可用时保留选择器异常。
    """
    page._tui_mounted_once = False
    page.render_guard = RenderGuard()
    _guard_mount(page)
    for name in dir(type(page)):
        if not name.startswith(("_render", "_sync", "_set_", "_paint")):
            continue
        method = getattr(page, name, None)
        if not callable(method):
            continue
        setattr(page, name, _guarded(page, method))


def _guard_mount(page: Widget) -> None:
    # 首次 on_mount 需要执行渲染，卸载检查仅适用于已完成挂载的页面。
    original = getattr(page, "on_mount", None)

    def on_mount() -> None:
        if original is not None:
            original()
        page._tui_mounted_once = True

    page.on_mount = on_mount


def _guarded(page: Widget, method: Callable[..., Any]) -> Callable[..., Any]:
    # 实例属性不参与描述符绑定，闭包必须保留页面对象与已绑定方法。
    name = getattr(method, "__name__", "")

    @functools.wraps(method)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        if not mounted(page):
            _record_skip(page, name)
            return None
        try:
            return method(*args, **kwargs)
        except NoMatches:
            # 检查后仍可能发生卸载，仅在控件不可用时忽略此竞态产生的异常。
            if mounted(page):
                raise
            _record_skip(page, name)
            return None

    return wrapper


def _record_skip(page: Widget, method: str) -> None:
    guard = page.render_guard
    guard._record_skip(method)
    _logger.debug(
        "TUI render skipped: page=%s method=%s skipped=%d", type(page).__name__, method, guard.skipped_renders
    )


def button_width(button: Button) -> int:
    """返回按钮的自然列宽，包括左右内边距。"""
    return display_width(str(button.label)) + 2


class ButtonFlow(Grid):
    """按可用宽度折行排列按钮，并保留控件状态。

    :param specs: ``(id, 标签)`` 或 ``(id, 标签, variant)`` 序列。
    :param breaks: 优先断行位置，各项为分组末尾按钮的标识。
    """

    _COL_GUTTER = 1

    DEFAULT_CSS = """
    ButtonFlow {
        grid-columns: auto;
        grid-rows: auto;
        grid-gutter: 0 1;
        height: auto;
        width: 100%;
    }
    ButtonFlow Button {
        min-width: 0;
        max-width: 100%;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    """

    def __init__(self, *specs: ButtonSpec, breaks: tuple[str, ...] = (), id: str | None = None) -> None:
        super().__init__(id=id)
        self._specs = specs
        self._breaks = breaks
        # 重新排列时保留按钮实例，避免丢失标签、禁用状态或焦点。
        self._buttons: dict[str, Button] = {}
        self._columns = 0
        self._last_width = 0

    def compose(self) -> ComposeResult:
        """按声明顺序创建按钮。"""
        for spec in self._specs:
            yield self._build(spec[0])

    def on_mount(self) -> None:
        """首次排布前计算一次列数。"""
        self.relayout()

    def on_resize(self, event: events.Resize) -> None:
        """宽度变化后重新计算列数。"""
        self.relayout()

    def pre_layout(self, layout: Any) -> None:
        """布局前检查可用内容宽度变化（如 padding 变动），必要时重新计算列数。"""
        if self.is_mounted and self.size.width > 0:
            available = self.size.width - self.styles.gutter.width
            if available > 0 and available != self._last_width:
                self.relayout(available)

    def on_key(self, event: events.Key) -> None:
        """在按钮流内用左右方向键切换焦点。"""
        if event.key not in ("left", "right"):
            return
        buttons = [button for button in self.query(Button) if button.display is not False and not button.disabled]
        if len(buttons) < 2:
            return
        focused = self.screen.focused
        if focused not in buttons:
            return
        index = buttons.index(focused)
        delta = -1 if event.key == "left" else 1
        focus_now(buttons[(index + delta) % len(buttons)])
        event.stop()
        event.prevent_default()

    def relayout(self, width: int | None = None) -> None:
        """按 ``width`` 重新计算列数与列宽。

        :param width: 可用列数。默认取当前控件内容区宽度。
        """
        if width is None:
            available = (self.size.width - self.styles.gutter.width) if self.size.width > 0 else self.content_size.width
        else:
            available = width
        if available <= 0:
            return
        self._last_width = available
        columns = self._columns_for(available)
        self._columns = columns
        self.styles.grid_size_columns = columns
        self.styles.grid_columns = " ".join(str(min(value, available)) for value in self._column_widths(columns))

    def _columns_for(self, width: int) -> int:
        # 网格按列对齐，必须复核每列最大宽度与列间距之和，避免长短标签混排时溢出。
        rows = self._pack(width)
        columns = max((len(row) for row in rows), default=1)
        while columns > 1 and sum(self._column_widths(columns)) + self._COL_GUTTER * (columns - 1) > width:
            columns -= 1
        return max(1, columns)

    def _column_widths(self, columns: int) -> list[int]:
        widest = [0] * columns
        visible = [spec[0] for spec in self._specs if self._natural_width(spec[0]) > 0]
        for index, button_id in enumerate(visible):
            column = index % columns
            widest[column] = max(widest[column], self._natural_width(button_id))
        return widest

    def _pack(self, width: int) -> tuple[tuple[str, ...], ...]:
        # 优先保留语义分组。单个分组超出宽度时允许在组内换行。
        rows: list[list[str]] = []
        current: list[str] = []
        used = 0
        gutter = self._COL_GUTTER
        for group in self._groups():
            group_need = sum(self._natural_width(spec[0]) for spec in group) + gutter * max(len(group) - 1, 0)
            prefix = gutter if current else 0
            if current and used + prefix + group_need > width:
                rows.append(current)
                current, used = [], 0
            for spec in group:
                button_id = spec[0]
                item = self._natural_width(button_id)
                sep = gutter if current else 0
                if current and used + sep + item > width:
                    rows.append(current)
                    current, used = [], 0
                    sep = 0
                current.append(button_id)
                used += sep + item
        if current:
            rows.append(current)
        return tuple(tuple(row) for row in rows)

    def _natural_width(self, button_id: str) -> int:
        # 状态切换可能修改标签或隐藏按钮，宽度应以当前可见内容为准。
        button = self._buttons.get(button_id)
        if button is not None:
            return 0 if button.display is False else button_width(button)
        for spec in self._specs:
            if spec[0] == button_id:
                return display_width(spec[1]) + 2
        return 0

    def _groups(self) -> list[list[ButtonSpec]]:
        groups: list[list[ButtonSpec]] = []
        current: list[ButtonSpec] = []
        for spec in (item for item in self._specs if self._natural_width(item[0]) > 0):
            current.append(spec)
            if spec[0] in self._breaks:
                groups.append(current)
                current = []
        if current:
            groups.append(current)
        return groups

    def _build(self, button_id: str) -> Button:
        cached = self._buttons.get(button_id)
        if cached is not None:
            return cached
        for spec in self._specs:
            if spec[0] == button_id:
                variant = spec[2] if len(spec) > 2 else "default"
                button = Button(spec[1], id=button_id, variant=variant)
                self._buttons[button_id] = button
                return button
        raise KeyError(button_id)


class HelpScreen(Screen[None]):
    """快捷键帮助浮层，列出当前页面与全局快捷键，按 Esc / q / ? / F1 关闭。

    :param title: 标题。
    :param hint: 说明文字。
    :param rows: ``(键位, 说明)`` 列表，按展示顺序。
    :param close_label: 关闭按钮文字。
    :param nav_hint: 固定的导航说明，各页相同。
    """

    DEFAULT_CSS = """
    HelpScreen {
        align: center middle;
    }
    HelpScreen #help-box {
        width: 88;
        max-width: 94%;
        height: 80%;
        border: round $primary;
        background: $surface;
        padding: 1 1;
    }
    HelpScreen #help-title {
        text-style: bold;
    }
    HelpScreen #help-hint {
        color: $text-muted;
    }
    HelpScreen #help-nav {
        color: $text-muted;
    }
    HelpScreen #help-list {
        height: 1fr;
    }
    HelpScreen #help-actions {
        height: 3;
        align-horizontal: right;
    }
    """

    def __init__(
        self,
        *,
        title: str,
        rows: Sequence[tuple[str, str]],
        close_label: str,
        hint: str = "",
        nav_hint: str = "",
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.help_title = title
        self.help_hint = hint
        self.help_nav = nav_hint
        self.rows = tuple(rows)
        self.close_label = close_label

    def compose(self) -> ComposeResult:
        """装配标题、说明与键位清单。"""
        with Vertical(id="help-box"):
            yield Static(plain_text(self.help_title), id="help-title", markup=False)
            if self.help_hint:
                yield Static(plain_text(self.help_hint), id="help-hint", markup=False)
            if self.help_nav:
                yield Static(plain_text(self.help_nav), id="help-nav", markup=False)
            yield ListView(
                *[
                    ListItem(Static(plain_text(_help_row(key, description)), markup=False))
                    for key, description in self.rows
                ],
                id="help-list",
            )
            with Horizontal(id="help-actions"):
                yield Button(self.close_label, id="help-close", variant="primary")

    def on_mount(self) -> None:
        """打开时立即聚焦关闭按钮。"""
        focus_now(self.query_one("#help-close", Button))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """点击关闭按钮时关闭当前窗口。"""
        if event.button.id == "help-close":
            self.dismiss(None)

    def key_escape(self) -> None:
        """按 Esc 键关闭。"""
        self.dismiss(None)

    def key_q(self) -> None:
        """按 q 键关闭。"""
        self.dismiss(None)

    def key_question_mark(self) -> None:
        """再次按 ? 键关闭。"""
        self.dismiss(None)

    BINDINGS = [Binding("f1", "close_help", show=False)]

    def action_close_help(self) -> None:
        """再次按 F1 键关闭。"""
        self.dismiss(None)


def _help_row(key: str, description: str) -> str:
    return f"{key:<14} {description}"


def show_help(
    app: App[Any],
    *,
    title: str,
    rows: Sequence[tuple[str, str]],
    close_label: str,
    hint: str = "",
    nav_hint: str = "",
) -> None:
    """打开快捷键帮助。"""
    push_screen(app, HelpScreen(title=title, rows=rows, close_label=close_label, hint=hint, nav_hint=nav_hint))


def pop_screen(app: App[Any]) -> Any:
    """弹出当前页面。"""
    return app.pop_screen()


def widget_cells(widget: Widget) -> tuple[int, int]:
    """返回控件宽度和高度，单位分别为终端列和行。"""
    size = widget.size
    return int(size.width), int(size.height)


# endregion


# region 运行、鼠标与进度。


def is_interactive_terminal() -> bool:
    """判断标准输入输出是否连接交互终端。"""
    return bool(sys.stdin.isatty() and sys.stdout.isatty())


def set_text_selection(widget: Widget, enabled: bool) -> None:
    """设置鼠标文本选择功能。

    :param widget: 目标控件。
    :param enabled: 是否允许选择文本。
    """
    if hasattr(widget, "ALLOW_SELECT"):
        try:
            widget.ALLOW_SELECT = enabled
        except AttributeError:
            return


def run_app(app: App[Any], *, mouse: bool = True, headless: bool = False) -> Any:
    """运行应用。

    :param app: 应用实例。
    :param mouse: 是否请求鼠标追踪。哑终端或 tmux 下可关闭以规避转义序列残留。
    :param headless: 是否无头运行，供自检使用。
    :return: ``App.run`` 的返回值。
    """
    return app.run(headless=headless, mouse=mouse)


@asynccontextmanager
async def app_test(app: App[Any], size: tuple[int, int] = (80, 24)) -> AsyncIterator[Pilot[Any]]:
    """以无界面模式运行应用，并提供交互测试控制器。

    :param app: 应用实例。
    :param size: 虚拟终端尺寸，单位为列和行。
    """
    try:
        async with app.run_test(headless=True, size=size) as pilot:
            yield pilot
    except WorkerFailed as error:
        # 原始异常可能保存在 WorkerFailed.error 或 __cause__ 中，必须检查两种来源。
        cause = getattr(error, "error", None) or error.__cause__
        if app.is_running or not isinstance(cause, NoMatches):
            raise


def progress_phase(bar: ProgressBar, done: float, total: float = 100.0) -> None:
    """按已完成阶段更新进度条。

    :param bar: 进度条控件。
    :param done: 已完成阶段数。
    :param total: 阶段总数。
    """
    bar.update(total=total, progress=done)


def progress_reset(bar: ProgressBar) -> None:
    """重置进度条。"""
    bar.update(total=100.0, progress=0.0)


def status_log_css(page_name: str, *, status_id: str = "status") -> str:
    """返回可展开底部操作日志面板与状态栏行的公共样式。"""
    return f"""
    {page_name} #log-pane {{
        height: 8;
        min-height: 4;
        border: round $primary;
        padding: 0 1;
        display: none;
    }}
    {page_name} #log {{
        width: 1fr;
    }}
    {page_name} #status-row {{
        height: 1;
    }}
    {page_name} #{status_id} {{
        width: 1fr;
        height: 1;
        padding: 0 1;
        color: $text-muted;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }}
    {page_name} #log-toggle {{
        width: auto;
        height: 1;
        padding: 0 1;
        background: $panel;
        color: $primary;
        text-wrap: nowrap;
    }}
    {page_name} #log-toggle:hover {{
        background: $primary 25%;
        color: $text;
    }}
    {page_name} #log-toggle:focus {{
        background: $primary;
        color: $background;
        text-style: bold;
    }}
    """


class LogToggle(Static):
    """可聚焦、支持回车与空格切换的底部日志展开按钮。"""

    can_focus = True

    DEFAULT_CSS = """
    LogToggle {
        width: auto;
        height: 1;
        padding: 0 1;
        background: $panel;
        color: $primary;
        text-wrap: nowrap;
    }
    LogToggle:hover {
        background: $primary 25%;
        color: $text;
    }
    LogToggle:focus {
        background: $primary;
        color: $background;
        text-style: bold;
    }
    """

    def on_key(self, event: events.Key) -> None:
        """聚焦时按回车或空格展开/收起日志面板。"""
        if event.key not in ("enter", "space"):
            return
        for ancestor in self.ancestors:
            toggle = getattr(ancestor, "toggle_log", None)
            if callable(toggle):
                toggle()
                event.stop()
                event.prevent_default()
                return


class StatusLogMixin:
    """为带独立底部状态栏的页面提供可展开的操作日志抽屉。"""

    _LOG_LINE_LIMIT = 400

    def _init_status_log(self) -> None:
        self._log_lines: list[str] = []
        self._log_visible: bool = False

    def compose_status_log(self, initial_status: str, *, status_id: str = "status") -> ComposeResult:
        """装配可展开的日志面板以及包含状态文本与展开按钮的底栏。"""
        with VerticalScroll(id="log-pane"):
            yield Static("", id="log", markup=False)
        with Horizontal(id="status-row"):
            yield Static(initial_status, id=status_id, markup=False)
            yield LogToggle("", id="log-toggle", markup=False)

    def _mount_status_log(self, *, title_key: str = "cli.tui.common.log_title") -> None:
        self.query_one("#log-pane", VerticalScroll).border_title = i18n.t(title_key)
        self._sync_log_toggle()

    @property
    def log_visible(self) -> bool:
        """返回操作日志面板当前是否展开。"""
        return self._log_visible

    @property
    def log_text(self) -> str:
        """返回操作日志面板中已收集的完整日志文本。"""
        return "\n".join(self._log_lines)

    def _set_log_visible(self, visible: bool) -> None:
        self._log_visible = visible
        pane = self.query_one("#log-pane", VerticalScroll)
        pane.display = visible
        if visible:
            self._render_log()
        self._sync_log_toggle()

    def _sync_log_toggle(self) -> None:
        count = len(self._log_lines)
        if self._log_visible:
            label = i18n.t("cli.tui.common.log_toggle_hide", count=count)
        elif count:
            label = i18n.t("cli.tui.common.log_toggle_show", count=count)
        else:
            label = i18n.t("cli.tui.common.log_toggle_show_empty")
        self.query_one("#log-toggle", Static).update(plain_text(label))

    def _render_log(self) -> None:
        text = "\n".join(self._log_lines) if self._log_lines else i18n.t("cli.tui.common.log_empty")
        self.query_one("#log", Static).update(plain_text(text))
        if self._log_visible:
            self.query_one("#log-pane", VerticalScroll).scroll_end(animate=False)

    def _append_log_line(self, line: str, *, dedupe_last: bool = False) -> None:
        text = line.rstrip()
        if not text:
            return
        if dedupe_last and self._log_lines and self._log_lines[-1] == text:
            return
        self._log_lines.append(text)
        if len(self._log_lines) > self._LOG_LINE_LIMIT:
            del self._log_lines[: len(self._log_lines) - self._LOG_LINE_LIMIT]
        if self._log_visible:
            self._render_log()
        self._sync_log_toggle()

    def _append_log_block(self, text: str, *, dedupe_last: bool = False) -> None:
        if not text:
            return
        for raw in text.splitlines():
            cleaned = raw.rstrip()
            if not cleaned:
                continue
            if dedupe_last and self._log_lines and self._log_lines[-1] == cleaned:
                continue
            self._log_lines.append(cleaned)
        if len(self._log_lines) > self._LOG_LINE_LIMIT:
            del self._log_lines[: len(self._log_lines) - self._LOG_LINE_LIMIT]
        if self._log_visible:
            self._render_log()
        self._sync_log_toggle()

    def _clear_log_lines(self) -> None:
        self._log_lines = []
        if self._log_visible:
            self._render_log()
        self._sync_log_toggle()

    def toggle_log(self) -> None:
        """展开或收起底部操作日志面板。"""
        self._set_log_visible(not self._log_visible)

    def action_toggle_log(self) -> None:
        """展开或收起底部操作日志面板的键位动作。"""
        self.toggle_log()

    def _handle_status_log_click(self, event: events.Click) -> bool:
        clicked = event.widget
        if clicked is None:
            return False
        try:
            status_row = self.query_one("#status-row")
        except Exception:  # noqa: BLE001 - 未挂载或无状态栏行时忽略。
            return False
        if status_row in clicked.ancestors_with_self:
            self.toggle_log()
            return True
        return False

    def on_click(self, event: events.Click) -> None:
        """点击底栏时切换操作日志面板的展开状态。"""
        self._handle_status_log_click(event)


# endregion


# 选项文本。未设置选项时显示占位提示。


class TerminalCapability:
    """终端能力的检测结果。"""

    def __init__(self, name: str, available: bool, detail: str) -> None:
        self.name = name
        self.available = available
        self.detail = detail

    def __str__(self) -> str:
        state = i18n.t("cli.tui.selfcheck.available" if self.available else "cli.tui.selfcheck.unavailable")
        return i18n.t("cli.tui.selfcheck.capability", name=self.name, state=state, detail=self.detail)


def terminal_capabilities() -> Iterator[TerminalCapability]:
    """读取当前终端的环境信息及可用能力。"""
    yield TerminalCapability(
        i18n.t("cli.tui.selfcheck.cap_interactive"),
        is_interactive_terminal(),
        f"stdin.isatty={sys.stdin.isatty()} stdout.isatty={sys.stdout.isatty()}",
    )
    yield TerminalCapability(
        i18n.t("cli.tui.selfcheck.cap_os"),
        True,
        f"{sys.platform} {os.environ.get('TERM') or i18n.t('cli.tui.selfcheck.term_unset')}",
    )
    yield TerminalCapability(
        i18n.t("cli.tui.selfcheck.cap_term_program"),
        bool(os.environ.get("TERM_PROGRAM")),
        os.environ.get("TERM_PROGRAM") or i18n.t("cli.tui.selfcheck.term_program_unset"),
    )
    yield TerminalCapability(
        i18n.t("cli.tui.selfcheck.cap_colorterm"),
        bool(os.environ.get("COLORTERM")),
        os.environ.get("COLORTERM") or i18n.t("cli.tui.selfcheck.not_set"),
    )
    yield TerminalCapability(
        i18n.t("cli.tui.selfcheck.cap_tmux"),
        bool(os.environ.get("TMUX")),
        os.environ.get("TMUX") or i18n.t("cli.tui.selfcheck.not_in_tmux"),
    )
    yield TerminalCapability(
        i18n.t("cli.tui.selfcheck.cap_ssh"),
        bool(os.environ.get("SSH_CONNECTION")),
        os.environ.get("SSH_CONNECTION") or i18n.t("cli.tui.selfcheck.not_ssh"),
    )
    frozen = bool(getattr(sys, "frozen", False)) or "__compiled__" in globals()
    yield TerminalCapability(
        i18n.t("cli.tui.selfcheck.cap_frozen"),
        frozen,
        i18n.t("cli.tui.selfcheck.frozen_flag" if frozen else "cli.tui.selfcheck.source_run"),
    )


# endregion
