"""Textual 兼容接口、终端宽度计算与公共控件。

TUI 的其他模块通过该模块使用 Textual 和 Rich。
"""

from __future__ import annotations

import asyncio
import datetime
import importlib
import importlib.resources
import logging
import os
import platform
import sys
import threading
import time
import traceback
import weakref
from collections.abc import AsyncIterator, Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from rich.cells import cell_len, chop_cells, get_character_cell_size
from rich.color import Color
from rich.markup import escape as _rich_escape
from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual import events, on, work
import functools

from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.css.stylesheet import Stylesheet
from textual.geometry import NULL_OFFSET, NULL_SPACING, Region, Size
from textual.layout import ArrangeResult, Layout, WidgetPlacement
from textual.pilot import Pilot
from textual.reactive import reactive
from textual.css.query import NoMatches
from textual.keys import format_key
from textual.screen import Screen
from textual.strip import Strip
from textual.theme import Theme
from textual.worker import WorkerFailed
from textual.widget import Widget
from textual.widgets import Button, Checkbox, Footer, Header, Input, Label, ListItem, ListView, ProgressBar, Static

try:
    from textual.widgets._toast import Toast as _ToastWidget
except Exception:  # noqa: BLE001 - 兼容未提供内部 Toast 类的 Textual 版本。
    _ToastWidget = None

from akaribot.cli import i18n
from akaribot.cli.invocation import is_interactive_terminal
from akaribot.cli.tui import layout_tree
from akaribot.cli.tui.terminal_graphics import (
    compute_native_cell_box,
    detect_cell_aspect_ratio,
    encode_kitty_clear,
    encode_native_frame,
    wrap_positioned_sequence,
)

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
    "DockDragGhost",
    "DockDropPreview",
    "DockPane",
    "DockPaneHeader",
    "DockWorkspace",
    "DragHandle",
    "FatalAppBase",
    "FloatingMascotOverlay",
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
    "PixelCanvas",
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
    "emit_fatal_stderr",
    "events",
    "extract_fatal_errors",
    "fit_cells",
    "focus_first",
    "focus_now",
    "format_exception_traceback",
    "format_fatal_report",
    "highlight_row",
    "highlighted_index",
    "rebuild_rows",
    "install_akari_themes",
    "is_interactive_terminal",
    "load_page_layout",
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
    "save_page_layout",
    "set_text_selection",
    "status_log_css",
    "textual_version",
    "toggle_akari_theme",
    "truncate_cells",
    "wait_for_idle",
    "widget_cells",
    "work",
    "write_crash_log",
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

Textual 的键名以 ``slash`` 表示 ``/``，绑定时将 Unicode 名称等别名统一为该键名。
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
    """将 2 列文本按显示宽度对齐。

    :param rows: 二元组序列，依次为左列（标签）与右列（值）。
    :param gap: 2 列之间的空格数。
    :param align: 左列对齐方式。
    :return: 每行一条、左列已补齐的文本。
    """
    label_width = column_width(label for label, _ in rows)
    return [f"{pad_cells(label, label_width, align)}{' ' * gap}{value}" for label, value in rows]


# endregion


# region 包内资源与样式表。

# 用 Nuitka 打包后源文件路径不可用，样式表通过包内资源读取，缺失时使用内联样式。


def read_resource_text(package: str, resource: str) -> str | None:
    """读取包内文本资源。

    :param package: 包名，如 ``akaribot.cli.tui``。
    :param resource: 包内相对路径，如 ``app.tcss``。
    :return: 资源文本。资源缺失或当前打包方式不提供可读资源时返回 ``None``。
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
    """列出包内可读资源名称，供自检报告打包产物的资源是否可读。"""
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
    :param resource: 包内资源名称。
    :param fallback: 内联样式表文本。
    :return: 二元组，包含样式表文本与来源说明（``resource:app.tcss`` 或 ``inline:app.py``）。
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

    :param name: 主题名称。
    :param palette: 颜色映射，键与 :class:`~textual.theme.Theme` 的字段名称一致。
    :param dark: 是否为深色主题。
    :return: 主题对象。
    """
    return Theme(name=name, dark=dark, **palette)


def install_akari_themes(app: App[Any], *, dark: bool = True) -> str:
    """注册品牌主题并激活其中一个。

    :param app: 应用实例。
    :param dark: 设为 ``True`` 时激活深色版，否则激活浅色版。
    :return: 激活的主题名称。
    """
    app.register_theme(build_theme(AKARI_THEME_DARK, AKARI_DARK_PALETTE, dark=True))
    app.register_theme(build_theme(AKARI_THEME_LIGHT, AKARI_LIGHT_PALETTE, dark=False))
    chosen = AKARI_THEME_DARK if dark else AKARI_THEME_LIGHT
    app.theme = chosen
    return chosen


def toggle_akari_theme(app: App[Any]) -> str:
    """在品牌深色与浅色主题之间切换。

    :param app: 应用实例。
    :return: 切换后的主题名称。
    """
    chosen = AKARI_THEME_LIGHT if app.theme == AKARI_THEME_DARK else AKARI_THEME_DARK
    app.theme = chosen
    return chosen


# endregion


# region 应用、键位与消息。


def bind(key: str, action: str, description: str, *, show: bool = True) -> BindingType:
    """构造快捷键绑定并规范键名。

    :param key: 键名，如 ``q``、``ctrl+r``。
    :param action: 对应的键位动作名称。
    :param description: 快捷键说明。
    :param show: 是否在页脚显示。
    :return: Textual 绑定对象。
    """
    return Binding(KEY_ALIASES.get(key, key), action, description, show=show)


def key_display(key: str) -> str:
    """将键名格式化为按钮与页脚展示用的简短提示，如将 ``ctrl+r`` 转换为 ``^r``。"""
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

    :param items: 三元组 ``(key, action, description)`` 或包含 ``show`` 的四元组。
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
    """重建列表条目并恢复高亮至 ``index`` 行。

    ``clear()`` 的移除为异步操作。若未等待完成即挂载新条目，``index`` 赋值会作用于待移除的旧条目，
    导致新条目失去高亮。此处将 3 步放入 worker 顺序执行，并复用 :func:`highlight_row`。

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

    ``ListView`` 仅在 ``index`` 变化时更新高亮（``watch_index``）。
    列表重建后新条目均无高亮，且下标常与重建前相同，因此选中行不会自动高亮。

    此处明确设置目标条目的 ``highlighted`` 并同步 ``index``，下标越界时按未选中处理。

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
    # 任务注册与按需页面挂载可能存在延迟，需要一并等待后再检查忙碌状态。
    deadline = time.monotonic() + timeout
    wait_mounts = getattr(app, "wait_for_page_mounts", None)
    while True:
        if callable(wait_mounts):
            await wait_mounts(timeout=max(0.0, deadline - time.monotonic()))
        await app.workers.wait_for_complete()
        if not is_busy():
            return True
        if time.monotonic() >= deadline:
            return False
        await asyncio.sleep(0.01)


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
        except Exception:  # noqa: BLE001 - 跳过尚未初始化的候选控件。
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
    :param style: 可选的 Rich 样式名称。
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
    emitter = getattr(app, "emit_slot_event", None)
    if callable(emitter):
        try:
            emitter("notify", {"severity": severity, "title": title, "message": message})
        except Exception:  # noqa: BLE001 - 插槽事件分发异常不得中断通知流程。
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
        """初始化输入框与确认及取消按钮。"""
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
        """点击按钮提交或取消。"""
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
        """初始化标题、说明及各选项对应的按钮。"""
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
    # 按 Enter 键提交对话框。单击仅移动高亮，避免因误点击而直接执行。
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
    :param selected: 初始高亮的取值。找不到对应选项时高亮首项。
    :param validate: 接收取值与去除首尾空白的文本，返回错误说明。非空时显示在输入框下方并保持对话框打开。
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
        """初始化说明、选项列表、输入框、错误提示与 2 个按钮。"""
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
        # 列表边框占 2 行。
        return min(max(len(self.options), 1), self.LIST_ROWS) + 2

    def _fit(self) -> None:
        if not self.is_mounted:
            return
        # 输入框占 3 行。错误提示在窄屏幕终端下可能折行，按实际内容计算高度。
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
        """点击按钮提交或取消。"""
        if event.button.id == "pick-confirm":
            self.submit()
        elif event.button.id == "pick-cancel":
            self.dismiss(None)

    def key_escape(self) -> None:
        """按 Esc 键取消。"""
        self.dismiss(None)

    def submit(self) -> None:
        """校验并提交高亮项与输入文本。校验失败时显示原因并保持对话框打开。"""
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
    """记录页面不可用时跳过的渲染次数及最近一次方法名称。"""

    def __init__(self) -> None:
        self._skipped_renders = 0
        self._last_skipped_method = ""

    @property
    def skipped_renders(self) -> int:
        """因页面不可用而跳过的渲染次数。"""
        return self._skipped_renders

    @property
    def last_skipped_method(self) -> str:
        """最近一次因页面不可用而跳过的渲染方法名称，未跳过时为空字符串。"""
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
    # 首次 on_mount 需要渲染界面，卸载检查仅适用于已完成挂载的页面。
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
            # 检查后仍可能发生卸载，仅在控件不可用时忽略并发卸载产生的异常。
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
        """初始化标题、说明与键位清单。"""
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


def format_exception_traceback(error: BaseException) -> str:
    """将异常对象格式化为完整的标准 Python traceback 文本。

    :param error: 待格式化的异常实例。
    :return: 包含异常链与调用栈的纯文本。
    """
    target: BaseException = error
    if isinstance(error, WorkerFailed):
        inner = getattr(error, "error", None)
        if isinstance(inner, BaseException):
            target = inner
    if target.__traceback__ is not None:
        lines = traceback.format_exception(type(target), target, target.__traceback__)
        return "".join(lines).rstrip()
    active_type, active_exc, active_tb = sys.exc_info()
    if active_exc is not None and active_tb is not None and (active_exc is target or active_exc is error):
        return "".join(traceback.format_exception(active_type, active_exc, active_tb)).rstrip()
    return "".join(traceback.format_exception_only(type(target), target)).rstrip()


def format_fatal_report(
    records: Sequence[tuple[BaseException, str]],
    *,
    context: Mapping[str, Any] | None = None,
) -> str:
    """汇总崩溃上下文与完整 traceback，生成纯文本错误报告。

    :param records: ``(异常对象, traceback 文本)`` 序列。
    :param context: 可选界面运行状态快照。
    :return: 可直接写入日志文件或输出至标准错误的报告文本。
    """
    timestamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    meta: dict[str, Any] = {
        "time": timestamp,
        "python": platform.python_version(),
        "textual": textual_version(),
        "platform": platform.platform(),
    }
    if context:
        meta.update(context)
    header_lines = ["=== AkariBot TUI Fatal Error ==="]
    for key, value in meta.items():
        header_lines.append(f"{key}: {value}")
    blocks: list[str] = ["\n".join(header_lines)]
    seen_ids: set[int] = set()
    for error, raw_tb in records:
        marker = id(error)
        if marker in seen_ids:
            continue
        seen_ids.add(marker)
        text = raw_tb.strip() or format_exception_traceback(error)
        blocks.append(text)
    return "\n\n".join(blocks) + "\n"


def write_crash_log(report: str, path: Path) -> Path | None:
    """将崩溃报告追加写入指定日志文件，写入失败时返回 ``None``。

    :param report: 完整错误报告文本。
    :param path: 目标日志文件路径。
    :return: 实际写入路径，发生读写异常时返回 ``None``。
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(report)
            if not report.endswith("\n"):
                handle.write("\n")
            handle.write("\n")
        return path
    except OSError:
        return None


def emit_fatal_stderr(header: str, report: str) -> None:
    """向标准错误输出完整崩溃信息，避免流重定向导致输出丢失。

    :param header: 简要中文说明行。
    :param report: 完整错误报告文本。
    """
    payload = f"{header}\n{report}" if header else report
    stream = sys.stderr
    if stream is None or getattr(stream, "closed", False) or type(stream).__name__ == "_PrintCapture":
        stream = sys.__stderr__
    if stream is None:
        return
    try:
        stream.write(payload)
        stream.flush()
    except OSError:
        fallback = sys.__stderr__
        if fallback is not None and fallback is not stream:
            try:
                fallback.write(payload)
                fallback.flush()
            except OSError:
                return


def extract_fatal_errors(app: App[Any]) -> tuple[tuple[BaseException, str], ...]:
    """提取应用退出前记录的全部致命异常及其 traceback 文本。

    :param app: 已结束运行的应用实例。
    :return: 去重后的 ``(异常对象, traceback 文本)`` 元组。
    """
    items: list[tuple[BaseException, str]] = []
    seen_ids: set[int] = set()
    recorded = getattr(app, "_fatal_records", ())
    for error, text in recorded:
        if id(error) in seen_ids:
            continue
        seen_ids.add(id(error))
        items.append((error, text))
    primary = getattr(app, "_exception", None)
    if isinstance(primary, BaseException) and id(primary) not in seen_ids:
        items.append((primary, format_exception_traceback(primary)))
    return tuple(items)


class FatalAppBase(App[Any]):
    """捕获消息循环与事件循环致命异常的应用基类，确保崩溃时保留完整 Python traceback。"""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._fatal_records: list[tuple[BaseException, str]] = []
        self._suppress_textual_error_print = False

    def record_fatal_error(self, error: BaseException, *, formatted: str | None = None) -> None:
        """记录一条未捕获致命异常及其纯文本 traceback。

        :param error: 异常实例。
        :param formatted: 可选预格式化 traceback 文本。
        """
        if any(existing is error for existing, _ in self._fatal_records):
            return
        text = formatted if formatted else format_exception_traceback(error)
        self._fatal_records.append((error, text))

    def _handle_exception(self, error: Exception) -> None:
        # 先捕获纯文本 traceback，防止 Rich 展开局部变量失败而丢失错误堆栈。
        self.record_fatal_error(error)
        self._return_code = 1
        if self._exception is None:
            self._exception = error
            self._exception_event.set()
        try:
            super()._handle_exception(error)
        except Exception:  # noqa: BLE001 - 渲染异常堆栈失败时仍必须安全退出消息循环。
            self._close_messages_no_wait()

    def _print_error_renderables(self) -> None:
        if self._suppress_textual_error_print:
            self._exit_renderables.clear()
            return
        if not self._exit_renderables and self._fatal_records:
            emit_fatal_stderr("", format_fatal_report(self._fatal_records))
            return
        super()._print_error_renderables()

    async def run_async(self, *args: Any, **kwargs: Any) -> Any:
        """在事件循环上挂载未处理异常钩子，防止未等待的异步任务异常因标准错误重定向而丢失。"""
        loop = asyncio.get_running_loop()
        previous = loop.get_exception_handler()

        def _loop_exception_handler(active_loop: asyncio.AbstractEventLoop, ctx: dict[str, Any]) -> None:
            exc = ctx.get("exception")
            if isinstance(exc, BaseException):
                self.record_fatal_error(exc)
                if isinstance(exc, Exception) and self._exception is None and not self._exit:
                    self._handle_exception(exc)
                    return
            elif ctx.get("message"):
                note = RuntimeError(str(ctx["message"]))
                self.record_fatal_error(note, formatted=f"AsyncioError: {ctx['message']}")
            if previous is not None:
                previous(active_loop, ctx)

        loop.set_exception_handler(_loop_exception_handler)
        try:
            return await super().run_async(*args, **kwargs)
        finally:
            loop.set_exception_handler(previous)


def run_app(app: App[Any], *, mouse: bool = True, headless: bool = False) -> Any:
    """运行应用并拦截主循环未捕获异常与后台线程异常。

    :param app: 应用实例。
    :param mouse: 是否请求鼠标追踪。哑终端或 tmux 下可关闭以规避转义序列残留。
    :param headless: 是否以无界面模式运行，供自检使用。
    :return: ``App.run`` 的返回值，发生未捕获异常时返回 ``None`` 并由调用方读取错误记录。
    """
    if isinstance(app, FatalAppBase):
        app._suppress_textual_error_print = True
    prev_thread_hook = threading.excepthook

    def _thread_excepthook(args: threading.ExceptHookArgs) -> None:
        exc = args.exc_value
        if isinstance(exc, BaseException) and isinstance(app, FatalAppBase):
            tb_text = "".join(traceback.format_exception(args.exc_type, exc, args.exc_traceback)).rstrip()
            app.record_fatal_error(exc, formatted=tb_text)
        prev_thread_hook(args)

    threading.excepthook = _thread_excepthook
    try:
        return app.run(headless=headless, mouse=mouse)
    except Exception as error:  # noqa: BLE001 - 拦截退出备用屏幕前后向上抛出的异常以输出完整 traceback。
        if isinstance(app, FatalAppBase):
            app.record_fatal_error(error)
        elif getattr(app, "_exception", None) is None:
            app._exception = error
        app._return_code = 1
        return None
    finally:
        threading.excepthook = prev_thread_hook


@asynccontextmanager
async def app_test(app: App[Any], size: tuple[int, int] = (80, 24)) -> AsyncIterator[Pilot[Any]]:
    """以无界面模式运行应用，并提供交互测试控制器。

    :param app: 应用实例。
    :param size: 虚拟终端尺寸，单位为列和行。
    """
    isolate = getattr(app, "_isolate_host_prefs", None)
    if callable(isolate):
        isolate()
    try:
        async with app.run_test(headless=True, size=size) as pilot:
            yield pilot
    except WorkerFailed as error:
        # 原始异常可能保存在 WorkerFailed.error 或 __cause__ 中，必须检查 2 种来源。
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
    """可聚焦、支持按 Enter 键与空格切换的底部日志展开按钮。"""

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
        """聚焦时按 Enter 键或空格展开或收起日志面板。"""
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
        """初始化可展开的日志面板以及包含状态文本与展开按钮的底栏。"""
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


_CANVAS_KEYS = frozenset(
    {"enter", "space", "f", "m", "p", "plus", "equals_sign", "minus", "0", "escape", "left", "right"}
)
_UNSET: Any = object()
_DOCK_OVERLAYS: weakref.WeakSet[Widget] = weakref.WeakSet()


class PixelCanvas(Widget):
    """渲染像素帧并转发交互事件的画布控件，支持原生终端图像、纯背景实色块与半块字符绘制。

    :param on_click: 左键单击回调。
    :param on_double_click: 左键双击回调。
    :param on_context_menu: 右键点击打开菜单时的回调。
    :param on_hover: 鼠标移入回调。
    :param on_scroll: 滚轮滚动回调，向上传入 1，向下传入 -1。
    :param on_resize_stage: 舞台尺寸变更回调，传入内容区宽度与高度。
    :param on_key_action: 聚焦按键回调，传入键名并返回是否已处理该按键。
    :param render_mode: 绘制方式，支持 ``image``、``block`` 与 ``half``。
    :param fallback_render_mode: 原生图像受遮挡或不可用时的字符回退方式，支持 ``block`` 与 ``half``。
    :param graphics_protocol: 终端原生图像协议标识（``kitty``、``iterm2``、``sixel`` 或空字符串）。
    """

    ALLOW_SELECT = False
    can_focus = True

    def __init__(
        self,
        *,
        on_click: Callable[[], None] | None = None,
        on_double_click: Callable[[], None] | None = None,
        on_context_menu: Callable[[], None] | None = None,
        on_hover: Callable[[], None] | None = None,
        on_scroll: Callable[[int], None] | None = None,
        on_resize_stage: Callable[[int, int], None] | None = None,
        on_key_action: Callable[[str], bool] | None = None,
        render_mode: str = "half",
        fallback_render_mode: str = "half",
        graphics_protocol: str = "",
        transparent_bg: bool = False,
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__(name=name, id=id, classes=classes)
        self._frame: Any | None = None
        self._use_256: bool = False
        self._render_mode: str = render_mode if render_mode in ("image", "block", "half") else "half"
        self._fallback_render_mode: str = "block" if fallback_render_mode == "block" else "half"
        self._graphics_protocol: str = str(graphics_protocol or "")
        self._transparent_bg: bool = bool(transparent_bg)
        self._sampling_backdrop: bool = False
        self._last_backdrop_signature: Any = None
        self._backdrop_cache_key: tuple[int, int, int, int] | None = None
        self._backdrop_cache_rows: list[list[tuple[str, Style | None, int]]] | None = None
        self._on_click = on_click
        self._on_double_click = on_double_click
        self._on_context_menu = on_context_menu
        self._on_hover = on_hover
        self._on_scroll = on_scroll
        self._on_resize_stage = on_resize_stage
        self._on_key_action = on_key_action
        self._color_cache: list[Color | None] = []
        self._style_cache: dict[tuple[int, int, bool], Style | None] = {}
        self._trans_style_cache: dict[tuple[int, int, Color | None], Style | None] = {}
        self._cache_palette: Any = None
        self._cache_xterm: Any = None
        self._cache_use_256: bool = False
        self._cache_base_bg: Color | None = None
        self._render_pass_bg: Any = _UNSET
        self._render_pass_native_ok: bool | None = None
        self._last_frame_key: Any = None
        self._native_image_id: int = 1
        self._native_drawn: bool = False
        self._native_needs_redraw: bool = False
        self._native_flush_pending: bool = False
        self._last_native_signature: Any = None
        self._last_native_geometry: tuple[int, int, int, int] | None = None
        self._cell_aspect_cache: tuple[int, int, float] | None = None

    @property
    def render_mode(self) -> str:
        """返回当前画布使用的绘制方式（``image``、``block`` 或 ``half``）。"""
        return self._render_mode

    @property
    def graphics_protocol(self) -> str:
        """返回当前绑定的终端原生图像协议标识，未启用时为空字符串。"""
        return self._graphics_protocol

    @property
    def transparent_bg(self) -> bool:
        """返回画布当前是否启用了透明背景合成。"""
        return self._transparent_bg

    def invalidate_backdrop(self) -> None:
        """清除透明背景采样缓存与渲染背景色缓存。"""
        self._backdrop_cache_key = None
        self._backdrop_cache_rows = None
        self._last_backdrop_signature = None
        self._render_pass_bg = _UNSET
        self._render_pass_native_ok = None

    def set_transparent_bg(self, enabled: bool) -> None:
        """切换画布透明背景合成开关并按需重绘。

        :param enabled: 是否透过透明区域显示下层页面内容作为背景。
        """
        flag = bool(enabled)
        if flag == self._transparent_bg:
            return
        self._transparent_bg = flag
        self.invalidate_backdrop()
        self._last_native_signature = None
        self._native_needs_redraw = True
        self.set_class(flag, "-transparent-bg")
        self.refresh()

    def sync_transparent_backdrop(self) -> None:
        """在字符渲染且启用透明背景时检测下层内容变动并按需刷新画布。"""
        if not self._transparent_bg or not self.is_mounted or not self.display:
            return
        if self._render_mode == "image" and self._can_emit_native_image():
            return
        try:
            region = self.content_region
        except Exception:  # noqa: BLE001 - 控件尚未完成布局时跳过背景检测。
            return
        width = int(region.width)
        height = int(region.height)
        if width <= 0 or height <= 0:
            return
        rows = self._sample_backdrop_block(width, height, None)
        self._backdrop_cache_key = (int(region.x), int(region.y), width, height)
        self._backdrop_cache_rows = rows
        signature = tuple(
            tuple((ch, st.bgcolor.triplet if st and st.bgcolor else None) for ch, st, _ in row) for row in rows
        )
        if signature != self._last_backdrop_signature:
            self._last_backdrop_signature = signature
            self.refresh()

    def set_render_mode(
        self,
        mode: str,
        *,
        graphics_protocol: str | None = None,
        fallback_mode: str | None = None,
    ) -> None:
        """更新画布绘制方式并触发重绘。

        :param mode: 目标绘制方式，支持 ``image``、``block`` 与 ``half``。
        :param graphics_protocol: 可选终端原生图像协议标识。
        :param fallback_mode: 可选字符回退方式，支持 ``block`` 与 ``half``。
        """
        chosen = mode if mode in ("image", "block", "half") else "half"
        next_protocol = self._graphics_protocol if graphics_protocol is None else str(graphics_protocol or "")
        next_fallback = (
            self._fallback_render_mode if fallback_mode is None else ("block" if fallback_mode == "block" else "half")
        )
        if chosen != "image" or next_protocol != self._graphics_protocol:
            self.clear_native_image()
        changed = (
            chosen != self._render_mode
            or next_protocol != self._graphics_protocol
            or next_fallback != self._fallback_render_mode
        )
        self._render_mode = chosen
        self._graphics_protocol = next_protocol
        self._fallback_render_mode = next_fallback
        if changed:
            self._last_native_signature = None
            self._last_native_geometry = None
            self._native_needs_redraw = False
            self._render_pass_native_ok = None
            self.refresh()

    def clear_native_image(self) -> None:
        """清除当前终端中残留的原生图像放置记录。"""
        if self._native_drawn and self._graphics_protocol == "kitty":
            self._write_driver(encode_kitty_clear(image_id=self._native_image_id))
        self._native_drawn = False
        self._native_needs_redraw = False
        self._last_native_signature = None
        self._last_native_geometry = None
        self._render_pass_native_ok = None

    @staticmethod
    def _frame_content_key(frame: Any | None) -> Any:
        if frame is None:
            return None
        offset = getattr(frame, "offset", (0, 0))
        pixels = getattr(frame, "pixels", b"")
        if not isinstance(pixels, (bytes, bytearray)):
            pixels = tuple(tuple(row) if isinstance(row, (list, bytearray)) else row for row in pixels)
        return (
            int(getattr(frame, "size", 0)),
            pixels,
            int(offset[0]),
            int(offset[1]),
            int(getattr(frame, "headroom", 0)),
            id(getattr(frame, "palette", None)),
        )

    def set_frame(self, frame: Any | None) -> None:
        """更新当前显示的像素帧并按需触发重绘，画面内容未变化时跳过冗余刷新。

        :param frame: 满足像素帧协议的对象，为 ``None`` 时清空画布。
        """
        prev_frame = self._frame
        self._frame = frame
        self._render_pass_bg = _UNSET
        self._render_pass_native_ok = None
        if frame is None:
            self._last_frame_key = None
            self.clear_native_image()
            self._color_cache = []
            self._style_cache.clear()
            self._trans_style_cache.clear()
            self._cache_palette = None
            self._cache_xterm = None
            self.refresh()
            return
        is_image_mode = self._render_mode == "image"
        can_emit = self._can_emit_native_image() if is_image_mode else False
        if is_image_mode:
            if self._native_drawn and not can_emit:
                self.clear_native_image()
                self._last_frame_key = self._frame_content_key(frame)
                self.refresh()
                return
            if not self._native_drawn and can_emit:
                self._last_frame_key = self._frame_content_key(frame)
                self.refresh()
                return
        if frame is prev_frame and self._last_frame_key is not None:
            return
        content_key = self._frame_content_key(frame)
        if content_key == self._last_frame_key:
            return
        self._last_frame_key = content_key
        if can_emit and self._native_drawn:
            if self._transparent_bg and self._graphics_protocol == "sixel":
                self._native_needs_redraw = True
                self.refresh()
                return
            # 原生图像已就位时直接原地覆盖新帧，避免触发画布空白重绘导致图像先清除再重绘。
            self._schedule_native_direct_flush()
            return
        self.refresh()

    def _backdrop_exclude_root(self) -> Widget:
        for ancestor in self.ancestors:
            if isinstance(ancestor, FloatingMascotOverlay):
                return ancestor
        return self

    def _backdrop_excluded_widgets(self) -> set[Widget]:
        exclude_root = self._backdrop_exclude_root()
        excluded: set[Widget] = {exclude_root}
        stack = list(exclude_root._nodes)
        while stack:
            node = stack.pop()
            excluded.add(node)
            if node._nodes:
                stack.extend(node._nodes)
        return excluded

    def _sample_backdrop_block(
        self,
        width: int,
        height: int,
        fallback_style: Style | None = None,
    ) -> list[list[tuple[str, Style | None, int]]]:
        if width <= 0 or height <= 0 or self._sampling_backdrop or not self.is_mounted:
            return [[(" ", fallback_style, 1)] * max(0, width) for _ in range(max(0, height))]
        try:
            region = self.content_region
            visible_widgets = self.screen._compositor.visible_widgets
        except Exception:  # noqa: BLE001 - 控件尚未完成布局或无合成器时返回空白行。
            return [[(" ", fallback_style, 1)] * width for _ in range(height)]
        sy0 = int(region.y)
        sy1 = sy0 + height
        sx0 = int(region.x)
        sx1 = sx0 + width
        excluded = self._backdrop_excluded_widgets()
        grid: list[list[tuple[str, Style | None, int] | None]] = [[None] * width for _ in range(height)]
        remaining_row = [width] * height
        remaining_total = width * height
        self._sampling_backdrop = True
        try:
            for widget, (w_reg, w_clip) in visible_widgets.items():
                if widget in excluded or isinstance(widget, (DockDropPreview, DockDragGhost)):
                    continue
                inter = w_reg.intersection(w_clip)
                if not inter:
                    continue
                ov_l = max(sx0, inter.x)
                ov_r = min(sx1, inter.right)
                ov_t = max(sy0, inter.y)
                ov_b = min(sy1, inter.bottom)
                if ov_l >= ov_r or ov_t >= ov_b:
                    continue
                row_start = ov_t - sy0
                row_end = ov_b - sy0
                while row_start < row_end and remaining_row[row_start] <= 0:
                    row_start += 1
                while row_end > row_start and remaining_row[row_end - 1] <= 0:
                    row_end -= 1
                if row_start >= row_end:
                    continue
                req_t = sy0 + row_start
                req_h = row_end - row_start
                try:
                    lines = widget.render_lines(Region(ov_l - w_reg.x, req_t - w_reg.y, ov_r - ov_l, req_h))
                except Exception:  # noqa: BLE001 - 跳过当前不可渲染的下层控件。
                    continue
                if not lines:
                    continue
                base_col = ov_l - sx0
                for idx, line in enumerate(lines):
                    ry = row_start + idx
                    if ry >= row_end or remaining_row[ry] <= 0:
                        continue
                    cells = grid[ry]
                    rem = remaining_row[ry]
                    col = base_col
                    for seg in line:
                        if seg.control:
                            continue
                        st = seg.style
                        seg_bg: Style | None = None
                        seg_bg_ready = False
                        for ch in seg.text:
                            if col >= width:
                                break
                            cw = 1 if 32 <= ord(ch) < 127 else get_character_cell_size(ch)
                            if cw <= 0:
                                continue
                            if cw == 1:
                                if cells[col] is None:
                                    cells[col] = (ch, st, 1)
                                    rem -= 1
                                col += 1
                            else:
                                if col + 1 < width:
                                    if cells[col] is None and cells[col + 1] is None:
                                        cells[col] = (ch, st, 2)
                                        cells[col + 1] = ("", st, 0)
                                        rem -= 2
                                    else:
                                        if not seg_bg_ready:
                                            seg_bg = Style(bgcolor=st.bgcolor) if st and st.bgcolor else None
                                            seg_bg_ready = True
                                        if cells[col] is None:
                                            cells[col] = (" ", seg_bg, 1)
                                            rem -= 1
                                        elif cells[col + 1] is None:
                                            cells[col + 1] = (" ", seg_bg, 1)
                                            rem -= 1
                                elif cells[col] is None:
                                    if not seg_bg_ready:
                                        seg_bg = Style(bgcolor=st.bgcolor) if st and st.bgcolor else None
                                        seg_bg_ready = True
                                    cells[col] = (" ", seg_bg, 1)
                                    rem -= 1
                                col += 2
                    delta = remaining_row[ry] - rem
                    remaining_row[ry] = rem
                    remaining_total -= delta
                if remaining_total <= 0:
                    break
        finally:
            self._sampling_backdrop = False
        fallback_cell = (" ", fallback_style, 1)
        return [[cell if cell is not None else fallback_cell for cell in row] for row in grid]

    def _sample_backdrop_line(
        self,
        y: int,
        width: int,
        fallback_style: Style | None = None,
    ) -> list[tuple[str, Style | None, int]]:
        if width <= 0 or self._sampling_backdrop or not self.is_mounted:
            return [(" ", fallback_style, 1)] * max(0, width)
        try:
            region = self.content_region
            visible_widgets = self.screen._compositor.visible_widgets
        except Exception:  # noqa: BLE001 - 控件尚未完成布局或无合成器时返回空白行。
            return [(" ", fallback_style, 1)] * width
        sy = int(region.y) + int(y)
        sx0 = int(region.x)
        sx1 = sx0 + width
        excluded = self._backdrop_excluded_widgets()
        cells: list[tuple[str, Style | None, int] | None] = [None] * width
        remaining = width
        self._sampling_backdrop = True
        try:
            for widget, (w_reg, w_clip) in visible_widgets.items():
                if widget in excluded or isinstance(widget, (DockDropPreview, DockDragGhost)):
                    continue
                inter = w_reg.intersection(w_clip)
                if not inter or sy < inter.y or sy >= inter.bottom:
                    continue
                ov_l = max(sx0, inter.x)
                ov_r = min(sx1, inter.right)
                if ov_l >= ov_r:
                    continue
                try:
                    lines = widget.render_lines(Region(ov_l - w_reg.x, sy - w_reg.y, ov_r - ov_l, 1))
                except Exception:  # noqa: BLE001 - 跳过当前不可渲染的下层控件。
                    continue
                if not lines:
                    continue
                col = ov_l - sx0
                for seg in lines[0]:
                    if seg.control:
                        continue
                    st = seg.style
                    seg_bg = Style(bgcolor=st.bgcolor) if st and st.bgcolor else None
                    for ch in seg.text:
                        if col >= width:
                            break
                        cw = 1 if 32 <= ord(ch) < 127 else get_character_cell_size(ch)
                        if cw <= 0:
                            continue
                        if cw == 1:
                            if cells[col] is None:
                                cells[col] = (ch, st, 1)
                                remaining -= 1
                            col += 1
                        else:
                            if col + 1 < width:
                                if cells[col] is None and cells[col + 1] is None:
                                    cells[col] = (ch, st, 2)
                                    cells[col + 1] = ("", st, 0)
                                    remaining -= 2
                                elif cells[col] is None:
                                    cells[col] = (" ", seg_bg, 1)
                                    remaining -= 1
                                elif cells[col + 1] is None:
                                    cells[col + 1] = (" ", seg_bg, 1)
                                    remaining -= 1
                            elif cells[col] is None:
                                cells[col] = (" ", seg_bg, 1)
                                remaining -= 1
                            col += 2
                if remaining <= 0:
                    break
        finally:
            self._sampling_backdrop = False
        return [cell if cell is not None else (" ", fallback_style, 1) for cell in cells]

    def _backdrop_line_cached(
        self,
        y: int,
        width: int,
        height: int,
        fallback_style: Style | None = None,
    ) -> list[tuple[str, Style | None, int]]:
        if fallback_style is not None or y < 0 or y >= height:
            return self._sample_backdrop_line(y, width, fallback_style)
        try:
            region = self.content_region
            geom_key = (int(region.x), int(region.y), width, height)
        except Exception:  # noqa: BLE001 - 控件尚未完成布局时直接单行采样。
            return self._sample_backdrop_line(y, width, None)
        if self._backdrop_cache_rows is None or self._backdrop_cache_key != geom_key:
            self._backdrop_cache_rows = self._sample_backdrop_block(width, height, None)
            self._backdrop_cache_key = geom_key
        return self._backdrop_cache_rows[y]

    def _backdrop_strip(self, y: int, width: int, height: int, fallback_style: Style | None) -> Strip:
        backdrop = self._backdrop_line_cached(y, width, height, fallback_style)
        segments: list[Segment] = []
        run_chars: list[str] = []
        run_style: Style | None = None
        run_active = False
        x = 0
        while x < width:
            ch, st, cw = backdrop[x]
            if cw == 2 and x + 1 < width:
                cell_ch, cell_st = ch, st
                x += 2
            elif cw == 0:
                cell_ch = " "
                cell_st = Style(bgcolor=st.bgcolor) if st and st.bgcolor else fallback_style
                x += 1
            else:
                cell_ch, cell_st = ch, st
                x += 1
            if run_active and cell_st == run_style:
                run_chars.append(cell_ch)
            else:
                if run_active:
                    segments.append(Segment("".join(run_chars), run_style))
                run_chars = [cell_ch]
                run_style = cell_st
                run_active = True
        if run_active:
            segments.append(Segment("".join(run_chars), run_style))
        return Strip(segments, width)

    def _resolve_render_bgcolor(self, y: int, height: int) -> Color | None:
        if y == 0 or self._render_pass_bg is _UNSET:
            bg = self._base_bgcolor()
            self._render_pass_bg = bg if height > 1 else _UNSET
            return bg
        bg = self._render_pass_bg
        if y >= height - 1:
            self._render_pass_bg = _UNSET
        return bg

    def _resolve_render_can_emit_native(self, y: int, height: int) -> bool:
        if y == 0 or self._render_pass_native_ok is None:
            ok = self._can_emit_native_image()
            self._render_pass_native_ok = ok if height > 1 else None
            return ok
        ok = self._render_pass_native_ok
        if y >= height - 1:
            self._render_pass_native_ok = None
        return ok

    def render_line(self, y: int) -> Strip:
        """渲染第 ``y`` 行内容，按当前绘制方式合并相邻同色单元格。"""
        content = self.content_size
        width = int(content.width)
        height = int(content.height)
        transparent = self._transparent_bg
        base_bg = None if transparent else self._resolve_render_bgcolor(y, height)
        blank_style = Style(bgcolor=base_bg) if base_bg is not None else None
        if width <= 0 or height <= 0 or y < 0 or y >= height or self._frame is None:
            if transparent and width > 0 and height > 0 and 0 <= y < height:
                return self._backdrop_strip(y, width, height, None)
            return Strip.blank(max(0, width), blank_style)

        frame = self._frame
        size = int(getattr(frame, "size", 0))
        if size <= 0:
            return self._backdrop_strip(y, width, height, None) if transparent else Strip.blank(width, blank_style)
        if self._render_mode == "image":
            if self._resolve_render_can_emit_native(y, height):
                self._native_needs_redraw = True
                self._schedule_native_flush()
                return self._backdrop_strip(y, width, height, None) if transparent else Strip.blank(width, blank_style)
            self.clear_native_image()
            if self._fallback_render_mode == "block":
                if transparent:
                    return self._render_line_block_transparent(y, width, height, frame)
                return self._render_line_block(y, width, height, frame, base_bg, blank_style)
        elif self._render_mode == "block":
            if transparent:
                return self._render_line_block_transparent(y, width, height, frame)
            return self._render_line_block(y, width, height, frame, base_bg, blank_style)

        if transparent:
            return self._render_line_half_transparent(y, width, height, frame)

        pixels = frame.pixels
        palette = frame.palette
        xterm = getattr(frame, "xterm", ())
        headroom = int(getattr(frame, "headroom", 0))
        offset = getattr(frame, "offset", (0, 0))
        offset_x = int(offset[0])
        offset_y = int(offset[1])

        canvas_px_h = height * 2
        effective_headroom = min(headroom, max(0, canvas_px_h - size))
        total_px_h = size + effective_headroom
        # 底部透明桌宠将角色双脚贴齐画布底缘，使跳跃向上展开、落地紧贴底栏上方。
        stage_top_px = max(0, canvas_px_h - total_px_h)
        sprite_top_px = stage_top_px + effective_headroom + offset_y
        raw_left = (width - size) // 2 + offset_x
        sprite_left_px = max(0, min(width - size, raw_left)) if width >= size else (width - size) // 2

        sy_top = y * 2 - sprite_top_px
        sy_bot = y * 2 + 1 - sprite_top_px
        row_top = self._pixel_row(pixels, size, sy_top)
        row_bot = self._pixel_row(pixels, size, sy_bot)
        if row_top is None and row_bot is None:
            return Strip.blank(width, blank_style)

        use_256 = self._detect_use_256()
        self._ensure_palette_cache(palette, xterm, use_256, base_bg)

        segments: list[Segment] = []
        run_len = 0
        run_key: tuple[str, int, int] | None = None
        top_len = len(row_top) if row_top is not None else 0
        bot_len = len(row_bot) if row_bot is not None else 0

        for x in range(width):
            sx = x - sprite_left_px
            if 0 <= sx < size:
                top = int(row_top[sx]) if row_top is not None and sx < top_len else 0
                bot = int(row_bot[sx]) if row_bot is not None and sx < bot_len else 0
            else:
                top = 0
                bot = 0
            if top == bot:
                # 上下同色时使用空格背景填充，避免字形度量在实色区域引入水平接缝。
                key = (" ", 0, top)
            elif bot:
                # 异色单元优先使用下半块 ▄，避免等宽字体在 ▀ 上方留白导致水平层纹。
                key = ("▄", bot, top)
            elif base_bg is not None:
                key = ("▄", -1, top)
            else:
                key = ("▀", top, 0)
            if key != run_key:
                if run_len > 0 and run_key is not None:
                    style = self._style_for(run_key[1], run_key[2], palette, xterm, use_256, base_bg)
                    segments.append(Segment(run_key[0] * run_len, style))
                run_key = key
                run_len = 1
            else:
                run_len += 1

        if run_len > 0 and run_key is not None:
            style = self._style_for(run_key[1], run_key[2], palette, xterm, use_256, base_bg)
            segments.append(Segment(run_key[0] * run_len, style))

        return Strip(segments, width)

    def _render_line_block(
        self,
        y: int,
        width: int,
        height: int,
        frame: Any,
        base_bg: Color | None,
        blank_style: Style | None,
    ) -> Strip:
        # 每个像素占 2 列 × 1 行并仅用空格背景填充，避免字体块字符留白造成的上下描边。
        size = int(getattr(frame, "size", 0))
        pixels = frame.pixels
        palette = frame.palette
        xterm = getattr(frame, "xterm", ())
        headroom = int(getattr(frame, "headroom", 0))
        offset = getattr(frame, "offset", (0, 0))
        offset_x = int(offset[0])
        offset_y = int(offset[1])

        effective_headroom = min(headroom, max(0, height - size))
        total_rows = size + effective_headroom
        stage_top_row = max(0, height - total_rows)
        sprite_top_row = stage_top_row + effective_headroom + offset_y
        sy = y - sprite_top_row
        row = self._pixel_row(pixels, size, sy)
        if row is None:
            return Strip.blank(width, blank_style)

        sprite_cols = size * 2
        raw_left = (width - sprite_cols) // 2 + offset_x * 2
        sprite_left = max(0, min(width - sprite_cols, raw_left)) if width >= sprite_cols else (width - sprite_cols) // 2

        use_256 = self._detect_use_256()
        self._ensure_palette_cache(palette, xterm, use_256, base_bg)

        segments: list[Segment] = []
        run_len = 0
        run_idx: int | None = None
        row_len = len(row)
        sprite_right = sprite_left + sprite_cols
        for x in range(width):
            if sprite_left <= x < sprite_right:
                sx = (x - sprite_left) // 2
                idx = int(row[sx]) if sx < row_len else 0
            else:
                idx = 0
            if idx != run_idx:
                if run_len > 0 and run_idx is not None:
                    style = self._style_for(0, run_idx, palette, xterm, use_256, base_bg)
                    segments.append(Segment(" " * run_len, style))
                run_idx = idx
                run_len = 1
            else:
                run_len += 1

        if run_len > 0 and run_idx is not None:
            style = self._style_for(0, run_idx, palette, xterm, use_256, base_bg)
            segments.append(Segment(" " * run_len, style))

        return Strip(segments, width)

    def _render_line_half_transparent(self, y: int, width: int, height: int, frame: Any) -> Strip:
        size = int(getattr(frame, "size", 0))
        pixels = frame.pixels
        palette = frame.palette
        xterm = getattr(frame, "xterm", ())
        headroom = int(getattr(frame, "headroom", 0))
        offset = getattr(frame, "offset", (0, 0))
        offset_x = int(offset[0])
        offset_y = int(offset[1])

        canvas_px_h = height * 2
        effective_headroom = min(headroom, max(0, canvas_px_h - size))
        total_px_h = size + effective_headroom
        # 底部透明桌宠将角色双脚贴齐画布底缘，使跳跃向上展开、落地紧贴底栏上方。
        stage_top_px = max(0, canvas_px_h - total_px_h)
        sprite_top_px = stage_top_px + effective_headroom + offset_y
        raw_left = (width - size) // 2 + offset_x
        sprite_left_px = max(0, min(width - size, raw_left)) if width >= size else (width - size) // 2

        sy_top = y * 2 - sprite_top_px
        sy_bot = y * 2 + 1 - sprite_top_px
        row_top = self._pixel_row(pixels, size, sy_top)
        row_bot = self._pixel_row(pixels, size, sy_bot)
        if row_top is None and row_bot is None:
            return self._backdrop_strip(y, width, height, None)

        backdrop = self._backdrop_line_cached(y, width, height, None)
        use_256 = self._detect_use_256()
        colors = self._ensure_palette_cache(palette, xterm, use_256, self._cache_base_bg)
        top_len = len(row_top) if row_top is not None else 0
        bot_len = len(row_bot) if row_bot is not None else 0

        pairs: list[tuple[int, int]] = []
        is_trans: list[bool] = []
        for x in range(width):
            sx = x - sprite_left_px
            if 0 <= sx < size:
                top = int(row_top[sx]) if row_top is not None and sx < top_len else 0
                bot = int(row_bot[sx]) if row_bot is not None and sx < bot_len else 0
            else:
                top = 0
                bot = 0
            pairs.append((top, bot))
            is_trans.append(top == 0 and bot == 0)

        segments: list[Segment] = []
        run_chars: list[str] = []
        run_style: Style | None = None
        run_active = False
        x = 0
        while x < width:
            if is_trans[x]:
                ch, st, cw = backdrop[x]
                if cw == 2 and x + 1 < width and is_trans[x + 1]:
                    cell_ch, cell_st = ch, st
                    x += 2
                elif cw in (0, 2):
                    # 宽字符仅露出一半时以底色空格替代，避免不完整的字形错位。
                    cell_ch = " "
                    cell_st = Style(bgcolor=st.bgcolor) if st and st.bgcolor else None
                    x += 1
                else:
                    cell_ch, cell_st = ch, st
                    x += 1
            else:
                top, bot = pairs[x]
                under_style = backdrop[x][1]
                under_bg = under_style.bgcolor if under_style is not None else None
                if top == bot:
                    cell_ch = " "
                    cell_st = self._trans_style_for(0, top, None, colors)
                elif bot and top:
                    cell_ch = "▄"
                    cell_st = self._trans_style_for(bot, top, None, colors)
                elif bot:
                    cell_ch = "▄"
                    cell_st = self._trans_style_for(bot, 0, under_bg, colors)
                elif under_bg is not None:
                    cell_ch = "▄"
                    cell_st = self._trans_style_for(-1, top, under_bg, colors)
                else:
                    cell_ch = "▀"
                    cell_st = self._trans_style_for(top, 0, None, colors)
                x += 1
            if run_active and cell_st == run_style:
                run_chars.append(cell_ch)
            else:
                if run_active:
                    segments.append(Segment("".join(run_chars), run_style))
                run_chars = [cell_ch]
                run_style = cell_st
                run_active = True
        if run_active:
            segments.append(Segment("".join(run_chars), run_style))
        return Strip(segments, width)

    def _render_line_block_transparent(self, y: int, width: int, height: int, frame: Any) -> Strip:
        size = int(getattr(frame, "size", 0))
        pixels = frame.pixels
        palette = frame.palette
        xterm = getattr(frame, "xterm", ())
        headroom = int(getattr(frame, "headroom", 0))
        offset = getattr(frame, "offset", (0, 0))
        offset_x = int(offset[0])
        offset_y = int(offset[1])

        effective_headroom = min(headroom, max(0, height - size))
        total_rows = size + effective_headroom
        stage_top_row = max(0, height - total_rows)
        sprite_top_row = stage_top_row + effective_headroom + offset_y
        sy = y - sprite_top_row
        row = self._pixel_row(pixels, size, sy)
        if row is None:
            return self._backdrop_strip(y, width, height, None)

        backdrop = self._backdrop_line_cached(y, width, height, None)
        use_256 = self._detect_use_256()
        colors = self._ensure_palette_cache(palette, xterm, use_256, self._cache_base_bg)
        sprite_cols = size * 2
        raw_left = (width - sprite_cols) // 2 + offset_x * 2
        sprite_left = max(0, min(width - sprite_cols, raw_left)) if width >= sprite_cols else (width - sprite_cols) // 2
        sprite_right = sprite_left + sprite_cols
        row_len = len(row)

        indices: list[int] = []
        is_trans: list[bool] = []
        for x in range(width):
            if sprite_left <= x < sprite_right:
                sx = (x - sprite_left) // 2
                idx = int(row[sx]) if sx < row_len else 0
            else:
                idx = 0
            indices.append(idx)
            is_trans.append(idx == 0)

        segments: list[Segment] = []
        run_chars: list[str] = []
        run_style: Style | None = None
        run_active = False
        x = 0
        while x < width:
            if is_trans[x]:
                ch, st, cw = backdrop[x]
                if cw == 2 and x + 1 < width and is_trans[x + 1]:
                    cell_ch, cell_st = ch, st
                    x += 2
                elif cw in (0, 2):
                    cell_ch = " "
                    cell_st = Style(bgcolor=st.bgcolor) if st and st.bgcolor else None
                    x += 1
                else:
                    cell_ch, cell_st = ch, st
                    x += 1
            else:
                cell_ch = " "
                cell_st = self._trans_style_for(0, indices[x], None, colors)
                x += 1
            if run_active and cell_st == run_style:
                run_chars.append(cell_ch)
            else:
                if run_active:
                    segments.append(Segment("".join(run_chars), run_style))
                run_chars = [cell_ch]
                run_style = cell_st
                run_active = True
        if run_active:
            segments.append(Segment("".join(run_chars), run_style))
        return Strip(segments, width)

    def _terminal_driver(self) -> Any | None:
        try:
            app = self.app
            if getattr(app, "is_headless", False):
                return None
            return getattr(app, "_driver", None)
        except Exception:  # noqa: BLE001 - 未挂载或无活跃应用时跳过终端驱动写入。
            return None

    def _write_driver(self, data: str) -> None:
        if not data:
            return
        driver = self._terminal_driver()
        write = getattr(driver, "write", None)
        if not callable(write):
            return
        try:
            write(data)
            flush = getattr(driver, "flush", None)
            if callable(flush):
                flush()
        except Exception:  # noqa: BLE001 - 终端驱动写入失败不得中断界面主循环。
            return

    def _native_cell_aspect(self) -> float:
        try:
            term_size = self.app.size
            key_w, key_h = int(term_size.width), int(term_size.height)
        except Exception:  # noqa: BLE001 - 无活跃应用时直接读取单元格高宽比。
            return detect_cell_aspect_ratio()
        cached = self._cell_aspect_cache
        if cached is not None and cached[0] == key_w and cached[1] == key_h:
            return cached[2]
        ratio = detect_cell_aspect_ratio()
        self._cell_aspect_cache = (key_w, key_h, ratio)
        return ratio

    def _is_native_occluded(self) -> bool:
        if not self.is_mounted or not self.display or not self.visible:
            return True
        try:
            screen = self.screen
            if screen is not self.app.screen:
                return True
            region = self.content_region
        except Exception:  # noqa: BLE001 - 控件脱离屏幕栈时按被遮挡处理。
            return True
        if region.width <= 0 or region.height <= 0:
            return True
        for ancestor in self.ancestors:
            if isinstance(ancestor, FloatingMascotOverlay) and (
                ancestor.has_class("-dragging") or ancestor.has_class("-resizing")
            ):
                return True
        for overlay in _DOCK_OVERLAYS:
            if not overlay.is_mounted or not overlay.display or not overlay.visible:
                continue
            try:
                if overlay.screen is screen:
                    return True
            except Exception:  # noqa: BLE001 - 遮挡检测异常时按被遮挡处理，跳过原生图像输出。
                return True
        try:
            visible_widgets = screen._compositor.visible_widgets
        except Exception:  # noqa: BLE001 - 遮挡检测异常时按被遮挡处理，跳过原生图像输出。
            return True
        toast_cls = _ToastWidget
        if toast_cls is not None:
            overlay_types: tuple[type, ...] = (DockDropPreview, DockDragGhost, toast_cls)
            for widget, (w_reg, _) in visible_widgets.items():
                if not isinstance(widget, overlay_types):
                    continue
                if not widget.display or not widget.visible:
                    continue
                if isinstance(widget, (DockDropPreview, DockDragGhost)) or w_reg.overlaps(region):
                    return True
        else:
            for widget, (w_reg, _) in visible_widgets.items():
                if not isinstance(widget, (DockDropPreview, DockDragGhost)) and type(widget).__name__ != "Toast":
                    continue
                if not widget.display or not widget.visible:
                    continue
                if isinstance(widget, (DockDropPreview, DockDragGhost)) or w_reg.overlaps(region):
                    return True
        return False

    def _can_emit_native_image(self) -> bool:
        return (
            self._render_mode == "image"
            and bool(self._graphics_protocol)
            and self._frame is not None
            and self._terminal_driver() is not None
            and not self._is_native_occluded()
        )

    def _schedule_native_flush(self) -> None:
        if self._native_flush_pending or not self.is_mounted:
            return
        self._native_flush_pending = True
        self.call_after_refresh(self._flush_native_image)

    def _schedule_native_direct_flush(self) -> None:
        if self._native_flush_pending or not self.is_mounted:
            return
        self._native_flush_pending = True
        self.call_later(self._flush_native_image)

    def _flush_native_image(self) -> None:
        self._native_flush_pending = False
        self._render_pass_native_ok = None
        if not self._can_emit_native_image():
            self.clear_native_image()
            return
        frame = self._frame
        if frame is None:
            return
        region = self.content_region
        width = int(region.width)
        height = int(region.height)
        size = int(getattr(frame, "size", 0))
        if width <= 0 or height <= 0 or size <= 0:
            return
        headroom = int(getattr(frame, "headroom", 0))
        offset = getattr(frame, "offset", (0, 0))
        offset_x = int(offset[0])
        offset_y = int(offset[1])

        pad_top = max(0, min(headroom, size // 2))
        logical_h = size + pad_top
        cell_aspect = self._native_cell_aspect()
        stage_cols, stage_rows = compute_native_cell_box(width, height, size, logical_h, cell_aspect=cell_aspect)
        top_off = max(0, height - stage_rows) if self._transparent_bg else max(0, (height - stage_rows) // 2)
        raw_left = (width - stage_cols) // 2 + offset_x
        left_off = max(0, min(width - stage_cols, raw_left))
        term_row = int(region.y) + top_off + 1
        term_col = int(region.x) + left_off + 1
        geometry = (term_row, term_col, stage_cols, stage_rows)

        if (
            self._native_drawn
            and self._graphics_protocol != "kitty"
            and self._last_native_geometry is not None
            and geometry != self._last_native_geometry
            and not self._native_needs_redraw
        ):
            # 非 Kitty 协议无图像编号，占位矩形移动前必须通过画布空白重绘清除旧区域残影。
            self._native_needs_redraw = True
            self._last_native_geometry = None
            self.refresh()
            return

        base_bg = None if self._transparent_bg else self._base_bgcolor()
        bg_rgb: tuple[int, int, int] | None = None
        if (
            not self._transparent_bg
            and self._graphics_protocol in ("iterm2", "sixel")
            and base_bg is not None
            and base_bg.triplet is not None
        ):
            bg_rgb = (int(base_bg.triplet.red), int(base_bg.triplet.green), int(base_bg.triplet.blue))

        signature = (
            self._frame_content_key(frame),
            geometry,
            self._graphics_protocol,
            bg_rgb,
        )
        if self._native_drawn and not self._native_needs_redraw and signature == self._last_native_signature:
            return
        payload = encode_native_frame(
            frame,
            self._graphics_protocol,
            stage_cols,
            stage_rows,
            image_id=self._native_image_id,
            bg_rgb=bg_rgb,
            pad_top=pad_top,
            offset_y=offset_y,
        )
        if not payload:
            return
        self._write_driver(wrap_positioned_sequence(payload, term_row, term_col))
        self._native_drawn = True
        self._native_needs_redraw = False
        self._last_native_signature = signature
        self._last_native_geometry = geometry

    def on_unmount(self) -> None:
        """卸载画布时清理已发送至终端的原生图像。"""
        self.clear_native_image()

    def _base_bgcolor(self) -> Color | None:
        # 透明像素继承控件背景色，确保深色与浅色主题自动融合。
        try:
            return self.rich_style.bgcolor
        except Exception:  # noqa: BLE001 - 未挂载时保持透明背景。
            return None

    def _detect_use_256(self) -> bool:
        if self._use_256:
            return True
        try:
            color_system = self.app.console.color_system
        except Exception:  # noqa: BLE001 - 未挂载或无活跃应用时默认使用真彩色。
            return False
        return color_system in ("256", "standard")

    @staticmethod
    def _pixel_row(pixels: Any, size: int, sy: int) -> Any | None:
        if sy < 0 or sy >= size:
            return None
        if not isinstance(pixels, (bytes, bytearray)) and len(pixels) == size:
            row = pixels[sy]
            if isinstance(row, (bytes, bytearray, list, tuple)):
                return row
        start = sy * size
        if start >= len(pixels):
            return None
        return pixels[start : start + size]

    @staticmethod
    def _color_for(idx: int, palette: Any, xterm: Any, use_256: bool) -> Color | None:
        if idx <= 0:
            return None
        if use_256 and xterm and idx < len(xterm):
            return Color.from_ansi(int(xterm[idx]))
        if palette and idx < len(palette):
            entry = palette[idx]
            if isinstance(entry, str):
                return Color.parse(entry)
            return Color.from_rgb(int(entry[0]), int(entry[1]), int(entry[2]))
        return None

    def _ensure_palette_cache(
        self,
        palette: Any,
        xterm: Any,
        use_256: bool,
        base_bg: Color | None,
    ) -> list[Color | None]:
        if palette is not self._cache_palette or xterm is not self._cache_xterm or use_256 != self._cache_use_256:
            pal_len = len(palette) if palette else 0
            xt_len = len(xterm) if (use_256 and xterm) else 0
            limit = max(pal_len, xt_len)
            colors: list[Color | None] = [None] * limit
            for idx in range(1, limit):
                colors[idx] = self._color_for(idx, palette, xterm, use_256)
            self._color_cache = colors
            self._style_cache.clear()
            self._trans_style_cache.clear()
            self._cache_palette = palette
            self._cache_xterm = xterm
            self._cache_use_256 = use_256
            self._cache_base_bg = base_bg
        elif base_bg != self._cache_base_bg:
            self._style_cache.clear()
            self._cache_base_bg = base_bg
        return self._color_cache

    def _trans_style_for(
        self,
        fg_idx: int,
        bg_idx: int,
        under_bg: Color | None,
        colors: list[Color | None],
    ) -> Style | None:
        cache_key = (fg_idx, bg_idx, under_bg)
        cached = self._trans_style_cache.get(cache_key, _UNSET)
        if cached is not _UNSET:
            return cached
        color_count = len(colors)
        fg = under_bg if fg_idx < 0 else (colors[fg_idx] if 0 < fg_idx < color_count else None)
        bg = colors[bg_idx] if 0 < bg_idx < color_count else under_bg
        style = None if fg is None and bg is None else Style(color=fg, bgcolor=bg)
        if len(self._trans_style_cache) >= 2048:
            self._trans_style_cache.clear()
        self._trans_style_cache[cache_key] = style
        return style

    def _style_for(
        self,
        fg_idx: int,
        bg_idx: int,
        palette: Any,
        xterm: Any,
        use_256: bool,
        base_bg: Color | None,
    ) -> Style | None:
        cache_key = (fg_idx, bg_idx, use_256)
        if cache_key in self._style_cache:
            return self._style_cache[cache_key]
        colors = self._color_cache
        color_count = len(colors)
        if fg_idx < 0:
            fg = base_bg
        elif 0 < fg_idx < color_count:
            fg = colors[fg_idx]
        else:
            fg = self._color_for(fg_idx, palette, xterm, use_256)
        if bg_idx:
            bg_color = colors[bg_idx] if 0 < bg_idx < color_count else self._color_for(bg_idx, palette, xterm, use_256)
            bg = bg_color or base_bg
        else:
            bg = base_bg
        style = None if fg is None and bg is None else Style(color=fg, bgcolor=bg)
        self._style_cache[cache_key] = style
        return style

    def on_click(self, event: events.Click) -> None:
        """分发画布的左键单击、双击与右键菜单事件。"""
        if event.button == 3:
            if self._on_context_menu is not None:
                self._on_context_menu()
                event.stop()
            return
        if event.button != 1:
            return
        if event.chain >= 2 and self._on_double_click is not None:
            self._on_double_click()
            event.stop()
            return
        if self._on_click is not None:
            self._on_click()
            event.stop()

    def on_enter(self, event: events.Enter) -> None:
        """鼠标移入画布时触发悬停回调。"""
        if self._on_hover is not None:
            self._on_hover()

    def on_mouse_scroll_up(self, event: events.MouseScrollUp) -> None:
        """滚轮向上滚动时触发放大回调。"""
        if self._on_scroll is not None:
            self._on_scroll(1)
            event.stop()

    def on_mouse_scroll_down(self, event: events.MouseScrollDown) -> None:
        """滚轮向下滚动时触发缩小回调。"""
        if self._on_scroll is not None:
            self._on_scroll(-1)
            event.stop()

    def on_resize(self, event: events.Resize) -> None:
        """控件尺寸变化时通知舞台重新计算布局。"""
        self.invalidate_backdrop()
        if self._on_resize_stage is not None:
            self._on_resize_stage(int(self.content_size.width), int(self.content_size.height))

    def on_key(self, event: events.Key) -> None:
        """聚焦时将指定快捷键转发至回调。"""
        if self._on_key_action is None or not self.has_focus or event.key not in _CANVAS_KEYS:
            return
        if self._on_key_action(event.key):
            event.stop()
            event.prevent_default()


class DragHandle(Widget):
    """支持鼠标拖拽调整尺寸与双击重置的分隔手柄。

    :param axis: 拖拽轴向，``x`` 表示水平拖拽，``y`` 表示垂直拖拽。
    :param on_drag_start: 开始拖拽时的回调。
    :param on_drag: 拖拽位移变化时的回调，参数为相对拖拽起点的列或行位移。
    :param on_drag_end: 结束拖拽时的回调。
    :param on_reset: 双击手柄时的重置回调。
    """

    ALLOW_SELECT = False
    can_focus = False

    def __init__(
        self,
        *,
        axis: str = "x",
        on_drag_start: Callable[[], None] | None = None,
        on_drag: Callable[[int], None] | None = None,
        on_drag_end: Callable[[], None] | None = None,
        on_reset: Callable[[], None] | None = None,
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        if axis not in ("x", "y"):
            raise ValueError(f"Unsupported drag axis: {axis!r}")
        super().__init__(name=name, id=id, classes=classes)
        self._axis = axis
        self._on_drag_start = on_drag_start
        self._on_drag = on_drag
        self._on_drag_end = on_drag_end
        self._on_reset = on_reset
        self._dragging = False
        self._drag_origin = 0
        self._last_delta = 0

    @property
    def axis(self) -> str:
        """返回当前拖拽轴向（``x`` 或 ``y``）。"""
        return self._axis

    def set_axis(self, axis: str) -> None:
        """动态切换分隔手柄的拖拽与绘制方向。

        :param axis: 拖拽轴向，``x`` 或 ``y``。
        """
        if axis not in ("x", "y"):
            raise ValueError(f"Unsupported drag axis: {axis!r}")
        if axis != self._axis:
            self._axis = axis
            self.refresh()

    def render_line(self, y: int) -> Strip:
        """按当前可用尺寸动态绘制分隔线。"""
        width = max(0, int(self.content_size.width))
        if width <= 0 or y < 0 or y >= int(self.content_size.height):
            return Strip.blank(width, self.rich_style)
        glyph = "│" if self._axis == "x" else "─"
        return Strip([Segment(glyph * width, self.rich_style)], width)

    def _pointer_coord(self, event: events.MouseEvent) -> int:
        if self._axis == "x":
            raw = event.screen_x if event.screen_x is not None else event.x
        else:
            raw = event.screen_y if event.screen_y is not None else event.y
        return int(raw)

    def _finish_drag(self) -> None:
        if not self._dragging:
            return
        self._dragging = False
        self.remove_class("-dragging")
        self.release_mouse()
        if self._on_drag_end is not None:
            self._on_drag_end()

    def on_mouse_down(self, event: events.MouseDown) -> None:
        """按下鼠标左键时捕获指针并进入拖拽状态。"""
        if event.button != 1:
            return
        self._dragging = True
        self._drag_origin = self._pointer_coord(event)
        self._last_delta = 0
        self.add_class("-dragging")
        self.capture_mouse()
        if self._on_drag_start is not None:
            self._on_drag_start()
        event.prevent_default()
        event.stop()

    def on_mouse_move(self, event: events.MouseMove) -> None:
        """拖拽期间根据相对起点的位移触发回调。"""
        if not self._dragging:
            return
        delta = self._pointer_coord(event) - self._drag_origin
        if delta == self._last_delta:
            return
        self._last_delta = delta
        if self._on_drag is not None:
            self._on_drag(delta)
        event.stop()

    def on_mouse_up(self, event: events.MouseUp) -> None:
        """松开鼠标时结束拖拽并释放指针捕获。"""
        if not self._dragging:
            return
        self._finish_drag()
        event.stop()

    def on_mouse_release(self, event: events.MouseRelease) -> None:
        """指针捕获被中断时清理拖拽状态。"""
        self._finish_drag()

    def on_unmount(self) -> None:
        """卸载时释放指针捕获并清理拖拽状态。"""
        self._finish_drag()
        try:
            if self.app.mouse_captured is self:
                self.release_mouse()
        except Exception:  # noqa: BLE001 - 退出阶段无活跃应用时忽略指针释放。
            return

    def on_click(self, event: events.Click) -> None:
        """双击手柄时触发尺寸重置回调。"""
        if event.chain >= 2 and self._on_reset is not None:
            self._on_reset()
            event.stop()


_DROP_ZONE_KEYS: dict[str, str] = {
    "center": "cli.tui.dock.zone_swap",
    "left": "cli.tui.dock.zone_left",
    "right": "cli.tui.dock.zone_right",
    "top": "cli.tui.dock.zone_top",
    "bottom": "cli.tui.dock.zone_bottom",
    "root_left": "cli.tui.dock.zone_root_left",
    "root_right": "cli.tui.dock.zone_root_right",
    "root_top": "cli.tui.dock.zone_root_top",
    "root_bottom": "cli.tui.dock.zone_root_bottom",
}

_DROP_ZONE_ICONS: dict[str, str] = {
    "center": "↔",
    "left": "◀",
    "right": "▶",
    "top": "▲",
    "bottom": "▼",
    "root_left": "▌",
    "root_right": "▐",
    "root_top": "▀",
    "root_bottom": "▄",
}


class DockPaneHeader(Horizontal):
    """内容框顶部的可拖拽标题栏。

    :param pane_id: 所属内容框标识。
    :param title: 显示标题文本。
    :param title_id: 可选标题控件 ID。
    :param actions: 可选右侧操作标签列表，每项为 ``(控件 ID, 显示文案)``。
    :param on_action: 点击右侧操作标签时的回调，传入控件 ID。
    """

    ALLOW_SELECT = False
    can_focus = False

    DEFAULT_CSS = """
    DockPaneHeader {
        dock: top;
        height: 1;
        width: 100%;
        background: $surface;
        color: $text-muted;
    }
    DockPaneHeader:hover {
        color: $primary;
    }
    DockPaneHeader.-dragging {
        background: $accent;
        color: $background;
        text-style: bold;
    }
    DockPaneHeader.-dragging .dock-pane-title,
    DockPaneHeader.-dragging .dock-pane-action {
        color: $background;
        text-style: bold;
    }
    DockPaneHeader .dock-pane-title {
        width: 1fr;
        height: 1;
        padding: 0 1;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    DockPaneHeader .dock-pane-action {
        width: auto;
        height: 1;
        padding: 0 1;
        color: $text-muted;
    }
    DockPaneHeader .dock-pane-action:hover {
        color: $accent;
    }
    """

    def __init__(
        self,
        pane_id: str,
        title: str,
        *,
        title_id: str | None = None,
        actions: Sequence[tuple[str, str]] = (),
        on_action: Callable[[str], None] | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.pane_id = pane_id
        self._title = title
        self._title_id = title_id
        self._actions = tuple(actions)
        self._on_action = on_action
        self._pointer_down = False
        self._dragging = False
        self._origin_x = 0
        self._origin_y = 0

    def compose(self) -> ComposeResult:
        """初始化标题文本与可选右侧操作标签。"""
        title_widget = Static(
            plain_text(self._formatted_title(self._title)),
            id=self._title_id,
            classes="dock-pane-title",
            markup=False,
        )
        # 禁用标题与操作标签的文本选择，避免拖拽内容框时触发终端全屏文本选择高亮。
        set_text_selection(title_widget, False)
        yield title_widget
        for action_id, label in self._actions:
            action_widget = Static(plain_text(label), id=action_id, classes="dock-pane-action", markup=False)
            set_text_selection(action_widget, False)
            yield action_widget

    @staticmethod
    def _formatted_title(text: str) -> str:
        return f"≡ {text}" if text else "≡"

    def _render_title_text(self) -> str:
        if self._dragging:
            return i18n.t("cli.tui.dock.dragging_header", title=self._title)
        return self._formatted_title(self._title)

    def _sync_title_widget(self) -> None:
        if not mounted(self):
            return
        try:
            widget = self.query_one(".dock-pane-title", Static)
        except Exception:  # noqa: BLE001 - 标题控件尚未挂载时跳过刷新。
            return
        widget.update(plain_text(self._render_title_text()))

    def set_title(self, title: str) -> None:
        """更新标题栏显示文本。"""
        if title == self._title:
            return
        self._title = title
        self._sync_title_widget()

    def set_action_label(self, action_id: str, label: str) -> None:
        """更新标题栏指定右侧操作标签的显示文本。

        :param action_id: 操作标签控件 ID。
        :param label: 新的显示文案。
        """
        updated = tuple((aid, label if aid == action_id else text) for aid, text in self._actions)
        if updated == self._actions:
            return
        self._actions = updated
        if not mounted(self):
            return
        try:
            widget = self.query_one(f"#{action_id}", Static)
        except Exception:  # noqa: BLE001 - 操作标签尚未挂载时跳过刷新。
            return
        widget.update(plain_text(label))

    def set_dragging_visual(self, active: bool) -> None:
        """切换标题栏在拖拽时的视觉状态与提示文本。"""
        flag = bool(active)
        self.set_class(flag, "-dragging")
        self._sync_title_widget()

    def _workspace(self) -> DockWorkspace | None:
        for ancestor in self.ancestors:
            if isinstance(ancestor, DockWorkspace):
                return ancestor
        return None

    def _pointer_xy(self, event: events.MouseEvent) -> tuple[int, int]:
        sx = event.screen_x if event.screen_x is not None else event.x
        sy = event.screen_y if event.screen_y is not None else event.y
        return int(sx), int(sy)

    def _is_action_widget(self, widget: Widget | None) -> bool:
        return widget is not None and widget.has_class("dock-pane-action")

    def on_mouse_down(self, event: events.MouseDown) -> None:
        """按下鼠标左键时准备拖拽内容框，点击操作标签则不启动拖拽。"""
        if event.button != 1 or self._is_action_widget(event.widget):
            return
        self._pointer_down = True
        self._dragging = False
        self._origin_x, self._origin_y = self._pointer_xy(event)
        try:
            clear_selection = getattr(self.screen, "clear_selection", None)
        except Exception:  # noqa: BLE001 - 控件脱离屏幕栈时跳过清理选择。
            clear_selection = None
        if callable(clear_selection):
            clear_selection()
        self.capture_mouse()
        event.prevent_default()
        event.stop()

    def on_mouse_move(self, event: events.MouseMove) -> None:
        """指针移动达到阈值后通知工作区更新停靠预览与浮动提示。"""
        if not self._pointer_down:
            return
        sx, sy = self._pointer_xy(event)
        if not self._dragging:
            if abs(sx - self._origin_x) + abs(sy - self._origin_y) < 1:
                return
            self._dragging = True
            self.set_dragging_visual(True)
            workspace = self._workspace()
            if workspace is not None:
                workspace._on_pane_drag_start(self.pane_id, self._origin_x, self._origin_y)
        workspace = self._workspace()
        if workspace is not None:
            workspace._on_pane_drag_move(self.pane_id, sx, sy)
        event.stop()

    def _finish_drag(self, sx: int, sy: int, *, commit: bool) -> None:
        if not self._pointer_down:
            return
        was_dragging = self._dragging
        self._pointer_down = False
        self._dragging = False
        self.set_dragging_visual(False)
        self.release_mouse()
        if was_dragging:
            workspace = self._workspace()
            if workspace is not None:
                workspace._on_pane_drag_end(self.pane_id, sx, sy, commit=commit)

    def on_mouse_up(self, event: events.MouseUp) -> None:
        """松开鼠标时提交停靠位置变更并释放指针捕获。"""
        if not self._pointer_down:
            return
        sx, sy = self._pointer_xy(event)
        self._finish_drag(sx, sy, commit=True)
        event.stop()

    def on_mouse_release(self, event: events.MouseRelease) -> None:
        """指针捕获意外中断时取消当前拖拽预览。"""
        self._finish_drag(self._origin_x, self._origin_y, commit=False)

    def on_unmount(self) -> None:
        """卸载时取消当前拖拽并释放指针捕获，避免残留未释放的捕获状态。"""
        self._finish_drag(self._origin_x, self._origin_y, commit=False)
        try:
            if self.app.mouse_captured is self:
                self.release_mouse()
        except Exception:  # noqa: BLE001 - 退出阶段无活跃应用时忽略指针释放。
            return

    def on_click(self, event: events.Click) -> None:
        """分发标题栏右侧操作标签的点击事件。"""
        clicked = event.widget
        if self._is_action_widget(clicked) and clicked is not None and clicked.id:
            if self._on_action is not None:
                self._on_action(clicked.id)
            event.stop()


class DockPane(Vertical):
    """平铺工作区中的单个可拖拽内容框。

    :param pane_id: 内容框在所属工作区内的唯一标识。
    :param title: 标题栏显示文本。
    :param min_width: 最小列宽约束。
    :param min_height: 最小行数约束。
    :param show_header: 宽屏幕下是否显示可拖拽标题栏。
    :param portable: 是否允许跨平铺工作区拖拽停靠。
    :param title_id: 可选标题控件 ID。
    :param actions: 可选标题栏右侧操作标签列表。
    :param on_action: 点击操作标签时的回调。
    :param id: 控件 ID。
    :param classes: 附加 CSS 类名。
    """

    DEFAULT_CSS = """
    DockPane {
        layout: vertical;
        width: 1fr;
        height: 1fr;
    }
    DockPane.-drag-source > * {
        opacity: 50%;
    }
    DockPane.-drag-source > DockPaneHeader {
        opacity: 100%;
        background: $accent;
        color: $background;
        text-style: bold;
    }
    """

    def __init__(
        self,
        pane_id: str,
        title: str,
        *,
        min_width: int = 12,
        min_height: int = 4,
        show_header: bool = True,
        portable: bool = False,
        title_id: str | None = None,
        actions: Sequence[tuple[str, str]] = (),
        on_action: Callable[[str], None] | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__(id=id, classes=classes)
        self.pane_id = pane_id
        self.pane_title = title
        self.min_width = max(1, int(min_width))
        self.min_height = max(1, int(min_height))
        self.show_header = bool(show_header)
        self.portable = bool(portable)
        self._title_id = title_id
        self._actions = tuple(actions)
        self._on_action = on_action
        self._header: DockPaneHeader | None = None

    def compose(self) -> ComposeResult:
        """初始化置顶的可拖拽标题栏。"""
        header = DockPaneHeader(
            self.pane_id,
            self.pane_title,
            title_id=self._title_id,
            actions=self._actions,
            on_action=self._on_action,
        )
        # 仅在明确关闭标题栏时写入行内样式，避免覆盖 .-compact 的样式表隐藏规则。
        if not self.show_header:
            header.display = False
        self._header = header
        yield header

    def set_title(self, title: str) -> None:
        """动态更新内容框标题。"""
        self.pane_title = title
        if self._header is not None:
            self._header.set_title(title)

    def set_action_label(self, action_id: str, label: str) -> None:
        """动态更新标题栏指定右侧操作标签的显示文本。

        :param action_id: 操作标签控件 ID。
        :param label: 新的显示文案。
        """
        self._actions = tuple((aid, label if aid == action_id else text) for aid, text in self._actions)
        if self._header is not None:
            self._header.set_action_label(action_id, label)

    @property
    def header(self) -> DockPaneHeader | None:
        """返回标题栏控件。"""
        return self._header


class DockDropPreview(Static):
    """拖拽内容框时叠加在目标区域上的停靠预览高亮框。"""

    ALLOW_SELECT = False
    can_focus = False

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        _DOCK_OVERLAYS.add(self)

    DEFAULT_CSS = """
    DockDropPreview {
        background: $primary 35%;
        border: heavy $accent;
        color: $text;
        text-style: bold;
        content-align: center middle;
        text-align: center;
    }
    DockDropPreview.-root-zone {
        background: $accent 35%;
        border: double $warning;
        color: $text;
        text-style: bold;
    }
    """


class DockDragGhost(Static):
    """拖拽内容框时跟随指针显示的浮动状态提示标签。"""

    ALLOW_SELECT = False
    can_focus = False

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        _DOCK_OVERLAYS.add(self)

    DEFAULT_CSS = """
    DockDragGhost {
        background: $accent;
        color: $background;
        text-style: bold;
        border: heavy $warning;
        padding: 0 1;
        content-align: center middle;
        text-align: center;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    """


class _DockTilingLayout(Layout):
    name = "dock-tiling"

    def __init__(self, workspace: DockWorkspace) -> None:
        self._workspace = workspace

    def arrange(
        self,
        parent: Widget,
        children: list[Widget],
        size: Size,
        greedy: bool = True,
    ) -> ArrangeResult:
        del greedy
        parent.pre_layout(self)
        return self._workspace._build_placements(children, size)

    def get_content_width(self, widget: Widget, container: Size, viewport: Size) -> int:
        del widget, viewport
        return container.width

    def get_content_height(self, widget: Widget, container: Size, viewport: Size, width: int) -> int:
        del widget, viewport, width
        return container.height


class DockWorkspace(Horizontal):
    """平铺停靠内容框容器，支持拖拽标题栏交换位置或分栏，以及拖拽边框缩放。

    继承 :class:`Horizontal` 以保持现有 ``query_one(..., Horizontal)`` 选择器兼容。

    :param workspace_id: 工作区唯一标识，用于偏好持久化。
    :param default_tree: 默认布局树根节点。
    :param initial_tree: 可选初始布局树（如从本机偏好恢复）。
    :param compact_min_width: 低于该列宽时进入紧凑模式并隐藏标题栏。
    :param compact_min_height: 低于该行数时进入紧凑模式并隐藏标题栏。
    :param compact_hide_splitters: 紧凑模式下是否隐藏分隔条以保留全部行列。
    :param narrow_tree: 可选窄屏幕回退布局树。
    :param narrow_width: 低于该列宽时切换至 ``narrow_tree`` 并附加 ``narrow`` 类。
    :param splitter_ids: 可选分隔条标识到控件 ID 的映射。
    :param on_layout_changed: 手动调整布局后触发的回调，传入最新布局树。
    :param on_split_drag_start: 开始拖拽分隔条时的回调，传入分隔条标识。
    :param on_split_drag_end: 结束拖拽分隔条时的回调，传入分隔条标识。
    :param id: 控件 ID。
    :param classes: 附加 CSS 类名。
    """

    DEFAULT_CSS = """
    DockWorkspace {
        width: 1fr;
        height: 1fr;
    }
    DockWorkspace.-compact > DockPane > DockPaneHeader {
        display: none;
    }
    DockWorkspace > DragHandle {
        color: $panel;
        background: $background;
    }
    DockWorkspace > DragHandle:hover {
        color: $primary;
    }
    DockWorkspace > DragHandle.-dragging {
        color: $accent;
        background: $panel;
    }
    """

    def __init__(
        self,
        workspace_id: str,
        default_tree: layout_tree.DockNode,
        *,
        initial_tree: layout_tree.DockNode | None = None,
        compact_min_width: int = 72,
        compact_min_height: int = 18,
        compact_hide_splitters: bool = True,
        narrow_tree: layout_tree.DockNode | None = None,
        narrow_width: int = 0,
        splitter_ids: Mapping[str, str] | None = None,
        on_layout_changed: Callable[[layout_tree.DockNode], None] | None = None,
        on_split_drag_start: Callable[[str], None] | None = None,
        on_split_drag_end: Callable[[str], None] | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__(id=id, classes=classes)
        self._tiling_layout = _DockTilingLayout(self)
        self.workspace_id = workspace_id
        self._default_tree = default_tree
        self._tree = initial_tree if initial_tree is not None else default_tree
        self._compact_min_width = max(0, int(compact_min_width))
        self._compact_min_height = max(0, int(compact_min_height))
        self._compact_hide_splitters = bool(compact_hide_splitters)
        self._narrow_tree = narrow_tree
        self._narrow_width = max(0, int(narrow_width))
        self._splitter_ids = dict(splitter_ids or {})
        self._on_layout_changed = on_layout_changed
        self._on_split_drag_start = on_split_drag_start
        self._on_split_drag_end = on_split_drag_end
        self._hidden_panes: set[str] = set()
        self._splitters: list[DragHandle] = []
        self._named_splitters: dict[str, DragHandle] = {}
        self._active_split_rects: dict[DragHandle, layout_tree.SplitterRect] = {}
        self._split_drag_origin: dict[DragHandle, tuple[str, int, int, int, int]] = {}
        self._last_plan = layout_tree.LayoutPlan(panes={}, splitters=())
        self._last_visible_ids: set[str] = set()
        self._drop_preview: DockDropPreview | None = None
        self._drag_ghost: DockDragGhost | None = None
        self._drag_source: str | None = None
        self._drag_origin: tuple[int, int] | None = None
        self._drag_pointer: tuple[int, int] | None = None
        self._drag_ghost_text: str = ""
        self._drop_target: tuple[str, layout_tree.DropZone, layout_tree.Rect] | None = None
        self._external_preview: tuple[layout_tree.DropZone, layout_tree.Rect] | None = None
        self._external_ghost: (
            tuple[tuple[int, int], str, tuple[layout_tree.DropZone, layout_tree.Rect] | None] | None
        ) = None
        self._active_target_ws: DockWorkspace | None = None
        self._pool_count = max(1, len(layout_tree.collect_leaf_ids(default_tree)))

    @property
    def layout(self) -> Layout:
        """返回平铺停靠布局器，覆盖父类水平布局样式。"""
        return self._tiling_layout

    @property
    def tree(self) -> layout_tree.DockNode:
        """返回当前宽屏幕布局树。"""
        return self._tree

    @property
    def default_tree(self) -> layout_tree.DockNode:
        """返回默认布局树。"""
        return self._default_tree

    @property
    def is_custom_layout(self) -> bool:
        """返回当前布局树是否偏离默认布局。"""
        return self._tree != self._default_tree

    @property
    def last_plan(self) -> layout_tree.LayoutPlan:
        """返回最近一次布局计算的矩形结果。"""
        return self._last_plan

    def compose(self) -> ComposeResult:
        """预先创建分隔条对象池与停靠预览浮层，以在拖拽期间保持内容框实例常驻。"""
        reserved_names = list(self._splitter_ids.items())
        for split_key, widget_id in reserved_names:
            handle = self._make_splitter(widget_id=widget_id)
            self._named_splitters[split_key] = handle
            self._splitters.append(handle)
            yield handle
        remaining = max(0, self._pool_count - len(reserved_names))
        for _ in range(remaining):
            handle = self._make_splitter(widget_id=None)
            self._splitters.append(handle)
            yield handle
        preview = DockDropPreview("", markup=False)
        preview.display = False
        self._drop_preview = preview
        yield preview
        ghost = DockDragGhost("", markup=False)
        ghost.display = False
        self._drag_ghost = ghost
        yield ghost

    def _make_splitter(self, *, widget_id: str | None) -> DragHandle:
        holder: list[DragHandle] = []

        def _on_start() -> None:
            self._handle_split_drag_start(holder[0])

        def _on_drag(delta: int) -> None:
            self._handle_split_drag(holder[0], delta)

        def _on_end() -> None:
            self._handle_split_drag_end(holder[0])

        def _on_reset() -> None:
            self._handle_split_reset(holder[0])

        handle = DragHandle(
            axis="x",
            on_drag_start=_on_start,
            on_drag=_on_drag,
            on_drag_end=_on_end,
            on_reset=_on_reset,
            id=widget_id,
        )
        holder.append(handle)
        handle.display = False
        return handle

    def _is_compact(self, width: int, height: int) -> bool:
        return (self._compact_min_width > 0 and width < self._compact_min_width) or (
            self._compact_min_height > 0 and height < self._compact_min_height
        )

    def _is_narrow(self, width: int) -> bool:
        return self._narrow_width > 0 and self._narrow_tree is not None and width < self._narrow_width

    def on_mount(self) -> None:
        """挂载时按当前尺寸同步紧凑与窄屏幕样式类。"""
        self._sync_responsive_classes(int(self.size.width), int(self.size.height))

    def on_resize(self, event: events.Resize) -> None:
        """容器尺寸变化时同步紧凑与窄屏幕样式类。"""
        self._sync_responsive_classes(int(event.size.width), int(event.size.height))

    def _sync_responsive_classes(self, width: int, height: int) -> None:
        if width <= 0 or height <= 0:
            return
        want_compact = self._is_compact(width, height)
        if self.has_class("-compact") != want_compact:
            self.set_class(want_compact, "-compact")
        if self._narrow_width > 0:
            want_narrow = self._is_narrow(width)
            if self.has_class("narrow") != want_narrow:
                self.set_class(want_narrow, "narrow")

    def pre_layout(self, layout: Any) -> None:
        """在布局计算前同步紧凑与窄屏幕样式类。"""
        del layout
        width = int(self.content_size.width) or int(self.size.width)
        height = int(self.content_size.height) or int(self.size.height)
        self._sync_responsive_classes(width, height)

    def _relayout(self) -> None:
        self._clear_arrangement_cache()
        self.refresh(layout=True)
        if self.is_mounted:
            for ancestor in self.ancestors:
                clear = getattr(ancestor, "_clear_arrangement_cache", None)
                if callable(clear):
                    clear()
            try:
                self.screen.refresh(layout=True)
            except Exception:  # noqa: BLE001 - 卸载或退出阶段无活跃屏幕时跳过刷新。
                return

    def set_pane_visible(self, pane_id: str, visible: bool) -> None:
        """显示或隐藏指定内容框，并自动折叠相邻分隔条。"""
        if visible:
            self._hidden_panes.discard(pane_id)
        else:
            self._hidden_panes.add(pane_id)
        for child in self.children:
            if isinstance(child, DockPane) and child.pane_id == pane_id:
                child.display = visible
        self._relayout()

    def set_tree(self, tree: layout_tree.DockNode, *, notify: bool = False) -> None:
        """替换当前布局树并刷新布局。

        :param tree: 新布局树根节点。
        :param notify: 是否触发 ``on_layout_changed`` 回调。
        """
        if tree == self._tree:
            return
        self._tree = tree
        self._relayout()
        if notify and self._on_layout_changed is not None:
            self._on_layout_changed(self._tree)

    def has_pane_in_tree(self, pane_id: str) -> bool:
        """判断当前布局树中是否包含指定内容框标识。"""
        return pane_id in layout_tree.collect_leaf_ids(self._tree)

    def move_pane(
        self,
        source_id: str,
        target_id: str,
        zone: layout_tree.DropZone,
        *,
        ratio: float | None = None,
    ) -> bool:
        """将源内容框与目标内容框交换位置，或停靠至目标内容框的指定方位。

        :param source_id: 源内容框标识。
        :param target_id: 目标内容框标识。
        :param zone: 停靠方位。
        :param ratio: 可选新分割节点的首子区域占比。
        :return: 布局是否发生变化。
        """
        updated = layout_tree.move_pane(self._tree, source_id, target_id, zone, ratio=ratio)
        if updated == self._tree:
            return False
        self.set_tree(updated, notify=True)
        return True

    def insert_external_pane(
        self,
        pane_id: str,
        target_id: str,
        zone: layout_tree.DropZone,
        *,
        ratio: float | None = None,
        notify: bool = True,
    ) -> bool:
        """将外部可跨区停靠的内容框插入当前工作区布局树。

        :param pane_id: 外部内容框标识。
        :param target_id: 目标内容框标识，外缘通栏停靠时可为空字符串。
        :param zone: 停靠方位。
        :param ratio: 可选新分割节点的首子区域占比。
        :param notify: 是否触发 ``on_layout_changed`` 回调。
        :return: 布局是否发生变化。
        """
        self._hidden_panes.discard(pane_id)
        updated = layout_tree.insert_pane(self._tree, pane_id, target_id, zone, ratio=ratio)
        if updated == self._tree:
            return False
        self.set_tree(updated, notify=notify)
        return True

    def remove_external_pane(self, pane_id: str, *, notify: bool = True) -> bool:
        """从当前工作区布局树中移除外部可跨区停靠的内容框。

        :param pane_id: 外部内容框标识。
        :param notify: 是否触发 ``on_layout_changed`` 回调。
        :return: 布局是否发生变化。
        """
        self._hidden_panes.discard(pane_id)
        updated = layout_tree.remove_pane(self._tree, pane_id)
        if updated is None or updated == self._tree:
            return False
        self.set_tree(updated, notify=notify)
        return True

    def resize_split(self, split_id: str, ratio: float, *, notify: bool = True) -> bool:
        """调整指定分割节点的比例。"""
        updated = layout_tree.resize_split(self._tree, split_id, ratio)
        if updated == self._tree:
            return False
        self.set_tree(updated, notify=notify)
        return True

    def adjust_pane_size(self, pane_id: str, delta_ratio: float, *, notify: bool = True) -> bool:
        """按比例步进调整指定内容框在其父分割中的占比。"""
        updated = layout_tree.adjust_pane_split(self._tree, pane_id, delta_ratio)
        if updated == self._tree:
            return False
        self.set_tree(updated, notify=notify)
        return True

    def reset_layout(self, *, notify: bool = True) -> None:
        """恢复默认内容框布局。"""
        self._tree = self._default_tree
        self._relayout()
        if notify and self._on_layout_changed is not None:
            self._on_layout_changed(self._tree)

    def pane(self, pane_id: str) -> DockPane | None:
        """按标识查找直接子内容框。"""
        for child in self.children:
            if isinstance(child, DockPane) and child.pane_id == pane_id:
                return child
        return None

    def _build_placements(self, children: list[Widget], size: Size) -> ArrangeResult:
        width = int(size.width)
        height = int(size.height)
        panes: dict[str, DockPane] = {}
        constraints: dict[str, layout_tree.PaneConstraints] = {}
        visible_ids: set[str] = set()
        for child in children:
            if isinstance(child, DockPane):
                panes[child.pane_id] = child
                constraints[child.pane_id] = layout_tree.PaneConstraints(
                    min_width=child.min_width,
                    min_height=child.min_height,
                )
                if child.pane_id not in self._hidden_panes and child.display is not False:
                    visible_ids.add(child.pane_id)

        self._sync_responsive_classes(width, height)
        compact = self._is_compact(width, height)
        narrow = self._is_narrow(width)
        active_tree = self._narrow_tree if narrow and self._narrow_tree is not None else self._tree
        splitter_size = 0 if (compact and self._compact_hide_splitters) else 1
        plan = layout_tree.compute_layout(
            active_tree,
            width,
            height,
            constraints,
            visible_ids,
            splitter_size=splitter_size,
        )
        self._last_plan = plan
        self._last_visible_ids = set(visible_ids)

        placements: list[WidgetPlacement] = []
        for pane_id, rect in plan.panes.items():
            widget = panes.get(pane_id)
            if widget is None or rect.width <= 0 or rect.height <= 0:
                continue
            placements.append(
                WidgetPlacement(
                    Region(rect.x, rect.y, rect.width, rect.height),
                    NULL_OFFSET,
                    NULL_SPACING,
                    widget,
                )
            )

        self._active_split_rects.clear()
        used_handles: set[DragHandle] = set()
        for sp in plan.splitters:
            handle = self._pick_splitter_handle(sp.split_id, used_handles)
            if handle is None:
                continue
            used_handles.add(handle)
            self._active_split_rects[handle] = sp
            handle.set_axis(sp.axis)
            if handle.display is not True:
                handle.display = True
            placements.append(
                WidgetPlacement(
                    Region(sp.rect.x, sp.rect.y, sp.rect.width, sp.rect.height),
                    NULL_OFFSET,
                    NULL_SPACING,
                    handle,
                    order=1,
                )
            )
        for handle in self._splitters:
            if handle not in used_handles and handle.display is not False:
                handle.display = False

        active_preview: tuple[layout_tree.DropZone, layout_tree.Rect] | None = None
        if self._drop_target is not None:
            active_preview = (self._drop_target[1], self._drop_target[2])
        elif self._external_preview is not None:
            active_preview = self._external_preview

        if self._drop_preview is not None and active_preview is not None and width > 0 and height > 0:
            _, p_rect = active_preview
            px = max(0, min(width - 1, p_rect.x))
            py = max(0, min(height - 1, p_rect.y))
            pw = min(width - px, p_rect.width)
            ph = min(height - py, p_rect.height)
            if pw > 0 and ph > 0:
                if self._drop_preview.display is not True:
                    self._drop_preview.display = True
                placements.append(
                    WidgetPlacement(
                        Region(px, py, pw, ph),
                        NULL_OFFSET,
                        NULL_SPACING,
                        self._drop_preview,
                        order=10,
                        overlay=True,
                    )
                )
        elif self._drop_preview is not None and self._drop_preview.display is not False:
            self._drop_preview.display = False

        ghost_pointer: tuple[int, int] | None = None
        ghost_text = ""
        ghost_preview: tuple[layout_tree.DropZone, layout_tree.Rect] | None = None
        if self._drag_source is not None and self._drag_pointer is not None and self._drag_ghost_text:
            ghost_pointer = self._drag_pointer
            ghost_text = self._drag_ghost_text
            ghost_preview = active_preview
        elif self._external_ghost is not None:
            ghost_pointer, ghost_text, screen_preview = self._external_ghost
            if screen_preview is not None:
                z, sr = screen_preview
                ghost_preview = (
                    z,
                    layout_tree.Rect(sr.x - int(self.region.x), sr.y - int(self.region.y), sr.width, sr.height),
                )

        if self._drag_ghost is not None and ghost_pointer is not None and ghost_text and width > 0 and height > 0:
            ghost_w = min(width, max(16, display_width(ghost_text) + 6))
            ghost_h = min(height, 3)
            local_x = ghost_pointer[0] - int(self.region.x)
            local_y = ghost_pointer[1] - int(self.region.y)
            gx = local_x - ghost_w // 2
            gy = local_y + 1
            if gy + ghost_h > height:
                gy = local_y - ghost_h
            gx = max(0, min(max(0, width - ghost_w), gx))
            gy = max(0, min(max(0, height - ghost_h), gy))
            # 停靠预览激活时避开其中心标签行与底部按钮栏区域，使指针浮层与预览文字同时可读。
            if ghost_preview is not None:
                zone, p_rect = ghost_preview
                mid_y = p_rect.y + p_rect.height // 2
                if zone == "root_bottom":
                    if p_rect.y >= ghost_h:
                        gy = p_rect.y - ghost_h
                    elif p_rect.height >= ghost_h + 4:
                        gy = p_rect.y + 1
                if gy <= mid_y < gy + ghost_h:
                    if p_rect.y >= ghost_h:
                        gy = p_rect.y - ghost_h
                    elif p_rect.bottom + ghost_h <= height:
                        gy = p_rect.bottom
                    elif mid_y >= ghost_h:
                        gy = mid_y - ghost_h
                    elif mid_y + 1 + ghost_h <= height:
                        gy = mid_y + 1
            if self._drag_ghost.display is not True:
                self._drag_ghost.display = True
            placements.append(
                WidgetPlacement(
                    Region(gx, gy, ghost_w, ghost_h),
                    NULL_OFFSET,
                    NULL_SPACING,
                    self._drag_ghost,
                    order=20,
                    overlay=True,
                )
            )
        elif self._drag_ghost is not None and self._drag_ghost.display is not False:
            self._drag_ghost.display = False

        return placements

    def _pick_splitter_handle(self, split_id: str, used: set[DragHandle]) -> DragHandle | None:
        preferred = self._named_splitters.get(split_id)
        if preferred is not None and preferred not in used:
            return preferred
        for handle in self._splitters:
            if handle not in used and handle not in self._named_splitters.values():
                return handle
        for handle in self._splitters:
            if handle not in used:
                return handle
        return None

    def _handle_split_drag_start(self, handle: DragHandle) -> None:
        sp = self._active_split_rects.get(handle)
        if sp is None:
            return
        if sp.axis == "x":
            origin_span = sp.rect.x - sp.parent_rect.x
            net_span = max(1, sp.parent_rect.width - sp.rect.width)
        else:
            origin_span = sp.rect.y - sp.parent_rect.y
            net_span = max(1, sp.parent_rect.height - sp.rect.height)
        self._split_drag_origin[handle] = (sp.split_id, origin_span, net_span, sp.first_min, sp.second_min)
        if self._on_split_drag_start is not None:
            self._on_split_drag_start(sp.split_id)

    def _handle_split_drag(self, handle: DragHandle, delta: int) -> None:
        saved = self._split_drag_origin.get(handle)
        if saved is None:
            return
        split_id, origin_span, net_span, first_min, second_min = saved
        if first_min + second_min <= net_span:
            target = max(first_min, min(net_span - second_min, origin_span + int(delta)))
        else:
            target = max(1, min(net_span - 1, origin_span + int(delta)))
        ratio = target / max(1, net_span)
        updated = layout_tree.resize_split(self._tree, split_id, ratio)
        if updated != self._tree:
            self._tree = updated
            self._relayout()

    def _handle_split_drag_end(self, handle: DragHandle) -> None:
        saved = self._split_drag_origin.pop(handle, None)
        if saved is None:
            return
        split_id = saved[0]
        if self._on_split_drag_end is not None:
            self._on_split_drag_end(split_id)
        if self._on_layout_changed is not None:
            self._on_layout_changed(self._tree)

    def _handle_split_reset(self, handle: DragHandle) -> None:
        sp = self._active_split_rects.get(handle)
        if sp is None:
            return
        updated = layout_tree.reset_split(self._tree, sp.split_id, self._default_tree)
        if updated != self._tree:
            self.set_tree(updated, notify=True)

    def _format_preview_label(self, title: str, zone: layout_tree.DropZone, p_rect: layout_tree.Rect) -> str:
        zone_label = i18n.t(_DROP_ZONE_KEYS[zone])
        icon = _DROP_ZONE_ICONS[zone]
        preview_key = "cli.tui.dock.preview_multiline" if p_rect.height >= 4 else "cli.tui.dock.preview_compact"
        return i18n.t(preview_key, title=title, icon=icon, zone=zone_label)

    def _apply_preview_widget(self, title: str, zone: layout_tree.DropZone, p_rect: layout_tree.Rect) -> None:
        if self._drop_preview is None:
            return
        self._drop_preview.set_class(zone in layout_tree.ROOT_DROP_ZONES, "-root-zone")
        self._drop_preview.update(plain_text(self._format_preview_label(title, zone, p_rect)))
        self._drop_preview.display = True

    def set_external_preview(self, source_title: str, zone: layout_tree.DropZone, p_rect: layout_tree.Rect) -> None:
        """显示来自外部工作区拖拽时的停靠预览浮层。"""
        next_val = (zone, p_rect)
        if self._external_preview != next_val:
            self._external_preview = next_val
            self._apply_preview_widget(source_title, zone, p_rect)
            self._relayout()

    def clear_external_preview(self) -> None:
        """清除外部工作区拖拽产生的停靠预览浮层。"""
        if self._external_preview is None:
            return
        self._external_preview = None
        if self._drop_preview is not None and self._drop_target is None:
            self._drop_preview.remove_class("-root-zone")
            self._drop_preview.display = False
        self._relayout()

    def set_external_ghost(
        self,
        screen_x: int,
        screen_y: int,
        text: str,
        preview_screen: tuple[layout_tree.DropZone, layout_tree.Rect] | None = None,
    ) -> None:
        """显示来自内层工作区的跨工作区拖拽状态浮层。"""
        self._external_ghost = ((screen_x, screen_y), text, preview_screen)
        if self._drag_ghost is not None:
            if text != self._drag_ghost_text:
                self._drag_ghost_text = text
                self._drag_ghost.update(plain_text(text))
            if self._drag_ghost.display is not True:
                self._drag_ghost.display = True
        self._relayout()

    def clear_external_ghost(self) -> None:
        """清除跨工作区拖拽时显示的状态浮层。"""
        if self._external_ghost is None:
            return
        self._external_ghost = None
        if self._drag_source is None:
            self._drag_ghost_text = ""
            if self._drag_ghost is not None:
                self._drag_ghost.display = False
        self._relayout()

    def _portable_workspaces(self) -> tuple[DockWorkspace | None, DockWorkspace | None]:
        try:
            app = self.app
        except Exception:  # noqa: BLE001 - 未挂载至应用时仅在当前工作区内停靠。
            return None, None
        provider = getattr(app, "portable_drop_workspaces", None)
        if not callable(provider):
            return None, None
        result = provider()
        if isinstance(result, tuple) and len(result) == 2:
            return result[0], result[1]
        return None, None

    def _ghost_host_for(self, source_id: str) -> DockWorkspace:
        source_pane = self.pane(source_id)
        if source_pane is not None and source_pane.portable:
            shell_ws, _ = self._portable_workspaces()
            if shell_ws is not None and shell_ws is not self:
                return shell_ws
        return self

    def _can_detach_to_float(self, source_id: str, screen_x: int, screen_y: int) -> bool:
        source_pane = self.pane(source_id)
        if source_pane is None or not source_pane.portable or self._drag_origin is None:
            return False
        if abs(int(screen_x) - self._drag_origin[0]) + abs(int(screen_y) - self._drag_origin[1]) < 4:
            return False
        try:
            return callable(getattr(self.app, "detach_portable_pane", None))
        except Exception:  # noqa: BLE001 - 未挂载至应用时不允许脱离至浮层。
            return False

    def _sync_drag_ghost(
        self,
        *,
        zone: layout_tree.DropZone | None = None,
        preview_screen: tuple[layout_tree.DropZone, layout_tree.Rect] | None = None,
        detach_float: bool = False,
    ) -> None:
        if self._drag_source is None or self._drag_pointer is None:
            return
        source_pane = self.pane(self._drag_source)
        title = source_pane.pane_title if source_pane is not None else self._drag_source
        if zone is not None:
            zone_label = i18n.t(_DROP_ZONE_KEYS[zone])
            text = i18n.t("cli.tui.dock.dragging_badge_target", title=title, zone=zone_label)
        elif detach_float:
            text = i18n.t("cli.tui.dock.dragging_badge_float", title=title)
        else:
            text = i18n.t("cli.tui.dock.dragging_badge", title=title)
        host = self._ghost_host_for(self._drag_source)
        if host is not self:
            self._drag_ghost_text = ""
            if self._drag_ghost is not None and self._drag_ghost.display:
                self._drag_ghost.display = False
            host.set_external_ghost(self._drag_pointer[0], self._drag_pointer[1], text, preview_screen=preview_screen)
            return
        if self._drag_ghost is None:
            return
        if text != self._drag_ghost_text:
            self._drag_ghost_text = text
            self._drag_ghost.update(plain_text(text))
        if self._drag_ghost.display is not True:
            self._drag_ghost.display = True

    def _on_pane_drag_start(self, source_id: str, screen_x: int, screen_y: int) -> None:
        self._drag_source = source_id
        self._drag_origin = (screen_x, screen_y)
        self._drag_pointer = (screen_x, screen_y)
        self._drop_target = None
        self._active_target_ws = None
        source_pane = self.pane(source_id)
        if source_pane is not None:
            source_pane.add_class("-drag-source")
        self._sync_drag_ghost()
        self._relayout()

    def _clear_peer_preview(self) -> None:
        if self._active_target_ws is not None and self._active_target_ws is not self:
            self._active_target_ws.clear_external_preview()
        self._active_target_ws = None

    def _on_pane_drag_move(self, source_id: str, screen_x: int, screen_y: int) -> None:
        if self._drag_source != source_id:
            return
        self._drag_pointer = (screen_x, screen_y)
        source_pane = self.pane(source_id)
        title = source_pane.pane_title if source_pane is not None else source_id
        resolved = self._resolve_active_drop(source_id, screen_x, screen_y)
        if resolved is None:
            self._clear_peer_preview()
            if self._drop_target is not None:
                self._drop_target = None
                if self._drop_preview is not None:
                    self._drop_preview.remove_class("-root-zone")
                    self._drop_preview.display = False
            self._sync_drag_ghost(detach_float=self._can_detach_to_float(source_id, screen_x, screen_y))
            self._relayout()
            return

        target_ws, target_id, zone, p_rect = resolved
        preview_screen = (
            zone,
            layout_tree.Rect(
                p_rect.x + int(target_ws.region.x),
                p_rect.y + int(target_ws.region.y),
                p_rect.width,
                p_rect.height,
            ),
        )
        if target_ws is self:
            self._clear_peer_preview()
            hit = (target_id, zone, p_rect)
            if hit != self._drop_target:
                self._drop_target = hit
                self._apply_preview_widget(title, zone, p_rect)
        else:
            if self._active_target_ws is not None and self._active_target_ws is not target_ws:
                self._active_target_ws.clear_external_preview()
            self._active_target_ws = target_ws
            if self._drop_target is not None:
                self._drop_target = None
                if self._drop_preview is not None:
                    self._drop_preview.remove_class("-root-zone")
                    self._drop_preview.display = False
            target_ws.set_external_preview(title, zone, p_rect)
        self._sync_drag_ghost(zone=zone, preview_screen=preview_screen)
        self._relayout()

    def _on_pane_drag_end(self, source_id: str, screen_x: int, screen_y: int, *, commit: bool) -> None:
        if self._drag_source != source_id:
            return
        source_pane = self.pane(source_id)
        is_portable = source_pane is not None and source_pane.portable
        ghost_host = self._ghost_host_for(source_id)
        resolved = self._resolve_active_drop(source_id, screen_x, screen_y) if commit else None
        detach_float = commit and resolved is None and self._can_detach_to_float(source_id, screen_x, screen_y)
        if source_pane is not None:
            source_pane.remove_class("-drag-source")
        self._clear_peer_preview()
        self._drag_source = None
        self._drag_origin = None
        self._drag_pointer = None
        self._drag_ghost_text = ""
        self._drop_target = None
        if self._drop_preview is not None:
            self._drop_preview.remove_class("-root-zone")
            self._drop_preview.display = False
        if self._drag_ghost is not None:
            self._drag_ghost.display = False
        if ghost_host is not self:
            ghost_host.clear_external_ghost()
        if resolved is None:
            if detach_float:
                try:
                    detach = getattr(self.app, "detach_portable_pane", None)
                except Exception:  # noqa: BLE001 - 未挂载至应用时放弃脱离浮层。
                    detach = None
                if callable(detach):
                    detach(source_id, screen_x, screen_y)
                    return
            self._relayout()
            return
        target_ws, target_id, zone, _ = resolved
        if target_ws is self:
            ratio = self._portable_ratio(source_id, target_ws, target_id, zone) if is_portable else None
            self.move_pane(source_id, target_id, zone, ratio=ratio)
            return
        try:
            transfer = getattr(self.app, "transfer_portable_pane", None)
        except Exception:  # noqa: BLE001 - 未挂载至应用时放弃跨工作区转移。
            transfer = None
        if callable(transfer):
            transfer(source_id, self, target_ws, target_id, zone)
        else:
            self._relayout()

    def _portable_ratio(
        self,
        source_id: str,
        target_ws: DockWorkspace,
        target_id: str,
        zone: layout_tree.DropZone,
    ) -> float | None:
        if zone == "center":
            return None
        try:
            ratio_fn = getattr(self.app, "portable_split_ratio", None)
        except Exception:  # noqa: BLE001 - 未挂载至应用时使用默认分割比例。
            return None
        if not callable(ratio_fn):
            return None
        if zone in layout_tree.ROOT_DROP_ZONES:
            width, height = int(target_ws.region.width), int(target_ws.region.height)
        else:
            pane = target_ws.pane(target_id)
            if pane is None:
                return None
            width, height = int(pane.region.width), int(pane.region.height)
        return ratio_fn(source_id, width, height, zone)

    def _resolve_active_drop(
        self,
        source_id: str,
        screen_x: int,
        screen_y: int,
    ) -> tuple[DockWorkspace, str, layout_tree.DropZone, layout_tree.Rect] | None:
        source_pane = self.pane(source_id)
        if source_pane is not None and source_pane.portable:
            portable_hit = self._resolve_portable_target(source_id, screen_x, screen_y)
            if portable_hit is not None:
                return portable_hit
            return None
        local = self._resolve_drop_target(source_id, screen_x, screen_y)
        if local is None:
            return None
        return self, local[0], local[1], local[2]

    def resolve_floating_drop(
        self,
        pane_id: str,
        screen_x: int,
        screen_y: int,
    ) -> tuple[DockWorkspace, str, layout_tree.DropZone, layout_tree.Rect] | None:
        """判定独立自由浮层拖拽至屏幕坐标时是否命中外层或页内停靠边缘。"""
        return self._resolve_portable_target(pane_id, screen_x, screen_y, from_floating=True)

    def _resolve_portable_target(
        self,
        source_id: str,
        screen_x: int,
        screen_y: int,
        *,
        from_floating: bool = False,
    ) -> tuple[DockWorkspace, str, layout_tree.DropZone, layout_tree.Rect] | None:
        shell_ws, page_ws = self._portable_workspaces()
        if shell_ws is None:
            if from_floating:
                return None
            local = self._resolve_drop_target(source_id, screen_x, screen_y)
            return None if local is None else (self, local[0], local[1], local[2])

        # 优先判定主工作区四边外缘通栏停靠，便于从页面内或浮层直接拖回外层独占整行或整列。
        shell_root = shell_ws._resolve_root_zone(
            source_id,
            screen_x,
            screen_y,
            check_noop=(not from_floating and shell_ws is self),
        )
        if shell_root is not None:
            return shell_ws, "", shell_root[0], shell_root[1]

        # 指针位于外层侧边导航框时始终归入外层停靠，中央区域默认对齐至侧边栏下方。
        nav_pane = shell_ws.pane("nav")
        nav_local = shell_ws._last_plan.panes.get("nav")
        if (
            nav_pane is not None
            and nav_pane.display
            and nav_local is not None
            and nav_pane.region.contains(screen_x, screen_y)
        ):
            nav_screen = layout_tree.Rect(
                nav_pane.region.x,
                nav_pane.region.y,
                nav_pane.region.width,
                nav_pane.region.height,
            )
            nav_zone = layout_tree.detect_drop_zone(nav_screen, screen_x, screen_y, allow_center=True)
            if nav_zone == "center":
                nav_zone = "bottom"
            return shell_ws, "nav", nav_zone, layout_tree.preview_rect(nav_local, nav_zone)

        # 指针位于活跃页面内部工作区时，边缘触发页内停靠，中央开阔区不触发停靠以允许脱离为自由浮层。
        if (
            page_ws is not None
            and page_ws.display
            and not page_ws.has_class("-compact")
            and not page_ws.has_class("narrow")
            and page_ws.region.contains(screen_x, screen_y)
        ):
            in_same_page = not from_floating and page_ws is self
            page_hit = page_ws._resolve_portable_page_drop(
                source_id,
                screen_x,
                screen_y,
                exclude_self=in_same_page,
            )
            if page_hit is not None:
                return page_ws, page_hit[0], page_hit[1], page_hit[2]
            return None

        # 页面工作区之外的主内容框边缘（如底栏与标题行）支持外层相对主内容框停靠，中央区域用于脱离浮层。
        shell_pane = shell_ws._resolve_pane_drop_target(
            source_id,
            screen_x,
            screen_y,
            allow_center=True,
        )
        if shell_pane is not None and shell_pane[1] != "center":
            return shell_ws, shell_pane[0], shell_pane[1], shell_pane[2]
        return None

    def _resolve_portable_page_drop(
        self,
        pane_id: str,
        screen_x: int,
        screen_y: int,
        *,
        exclude_self: bool,
    ) -> tuple[str, layout_tree.DropZone, layout_tree.Rect] | None:
        if not self._last_visible_ids:
            return None
        ws_region = self.region
        ws_screen = layout_tree.Rect(ws_region.x, ws_region.y, ws_region.width, ws_region.height)
        root_zone = layout_tree.detect_root_drop_zone(ws_screen, screen_x, screen_y, allow_top_rim=False)
        if root_zone is not None:
            if exclude_self:
                visible_tree = layout_tree.prune_tree(self._tree, self._last_visible_ids)
                if len(self._last_visible_ids) < 2 or layout_tree.is_root_dock_noop(visible_tree, pane_id, root_zone):
                    root_zone = None
            if root_zone is not None:
                local_ws = layout_tree.Rect(0, 0, ws_region.width, ws_region.height)
                return "", root_zone, layout_tree.preview_rect(local_ws, root_zone)
        for target_id, local_rect in self._last_plan.panes.items():
            if exclude_self and target_id == pane_id:
                continue
            pane = self.pane(target_id)
            if pane is None or not pane.display:
                continue
            region = pane.region
            if not region.contains(screen_x, screen_y):
                continue
            screen_rect = layout_tree.Rect(region.x, region.y, region.width, region.height)
            zone = layout_tree.detect_drop_zone(screen_rect, screen_x, screen_y, allow_center=True)
            if zone == "center":
                return None
            return target_id, zone, layout_tree.preview_rect(local_rect, zone)
        return None

    def _resolve_root_zone(
        self,
        source_id: str,
        screen_x: int,
        screen_y: int,
        *,
        check_noop: bool = True,
    ) -> tuple[layout_tree.DropZone, layout_tree.Rect] | None:
        if check_noop and len(self._last_visible_ids) < 2:
            return None
        ws_region = self.region
        ws_screen = layout_tree.Rect(ws_region.x, ws_region.y, ws_region.width, ws_region.height)
        source_pane = self.pane(source_id) if check_noop else None
        in_source_pane = source_pane is not None and source_pane.region.contains(screen_x, screen_y)
        in_own_header = in_source_pane and screen_y == ws_region.y
        # 指针位于源内容框自身底缘时扩大底部通栏触发带，便于垂直下拉直接独占整行。
        bottom_rim_rows = 3 if (in_source_pane and source_pane is not None and screen_y > source_pane.region.y) else 1
        root_zone = layout_tree.detect_root_drop_zone(
            ws_screen,
            screen_x,
            screen_y,
            allow_top_rim=not in_own_header,
            bottom_rim_rows=bottom_rim_rows,
        )
        if root_zone is None:
            return None
        if check_noop:
            visible_tree = layout_tree.prune_tree(self._tree, self._last_visible_ids)
            if layout_tree.is_root_dock_noop(visible_tree, source_id, root_zone):
                return None
        local_ws = layout_tree.Rect(0, 0, ws_region.width, ws_region.height)
        return root_zone, layout_tree.preview_rect(local_ws, root_zone)

    def _resolve_pane_drop_target(
        self,
        source_id: str,
        screen_x: int,
        screen_y: int,
        *,
        allow_center: bool = True,
    ) -> tuple[str, layout_tree.DropZone, layout_tree.Rect] | None:
        for pane_id, local_rect in self._last_plan.panes.items():
            if pane_id == source_id:
                continue
            pane = self.pane(pane_id)
            if pane is None or not pane.display:
                continue
            region = pane.region
            if not region.contains(screen_x, screen_y):
                continue
            screen_rect = layout_tree.Rect(region.x, region.y, region.width, region.height)
            zone = layout_tree.detect_drop_zone(screen_rect, screen_x, screen_y, allow_center=allow_center)
            return pane_id, zone, layout_tree.preview_rect(local_rect, zone)
        return None

    def resolve_external_drop(
        self,
        pane_id: str,
        screen_x: int,
        screen_y: int,
    ) -> tuple[str, layout_tree.DropZone, layout_tree.Rect] | None:
        """判定外部可跨区停靠的内容框拖入当前工作区时的目标内容框与停靠方位。"""
        if not self._last_visible_ids:
            return None
        ws_region = self.region
        ws_screen = layout_tree.Rect(ws_region.x, ws_region.y, ws_region.width, ws_region.height)
        root_zone = layout_tree.detect_root_drop_zone(ws_screen, screen_x, screen_y, allow_top_rim=False)
        if root_zone is not None:
            local_ws = layout_tree.Rect(0, 0, ws_region.width, ws_region.height)
            return "", root_zone, layout_tree.preview_rect(local_ws, root_zone)
        return self._resolve_pane_drop_target(pane_id, screen_x, screen_y, allow_center=False)

    def _resolve_drop_target(
        self,
        source_id: str,
        screen_x: int,
        screen_y: int,
    ) -> tuple[str, layout_tree.DropZone, layout_tree.Rect] | None:
        root_hit = self._resolve_root_zone(source_id, screen_x, screen_y, check_noop=True)
        if root_hit is not None:
            return "", root_hit[0], root_hit[1]
        return self._resolve_pane_drop_target(source_id, screen_x, screen_y, allow_center=True)


class FloatingMascotOverlay(Vertical):
    """脱离平铺布局框架的独立角色浮层容器，支持自由拖拽定位、边缘拖拽缩放、吸附停靠与底部透明桌宠模式。

    :param title: 浮层标题栏初始文本。
    :param close_label: 右侧关闭标签文案。
    :param on_close: 点击关闭标签时的回调。
    :param on_clamp_geometry: 裁剪坐标与尺寸的回调，签名 ``(x, y, width, height) -> (x, y, width, height)``。
    :param on_geometry_changed: 拖拽移动或缩放结束时的回调，传入最新 ``(x, y, width, height)``。
    :param on_drag_probe: 拖拽移动时探测停靠目标的回调，传入屏幕坐标 ``(sx, sy)``。
    :param on_dock_drop: 拖拽释放命中停靠目标时的回调，传入 ``(target_ws, target_id, zone)``。
    :param on_check_bottom_pet: 判定浮层是否进入页面底部透明桌宠触发区的回调。
    :param on_pet_mode_changed: 拖拽释放导致桌宠模式开关变化时的回调。
    :param on_pet_click: 桌宠模式下单击或双击角色的回调，参数表示是否为双击。
    :param on_pet_drag_start: 开始拖拽浮层或桌宠时的回调。
    :param on_pet_drag_end: 结束拖拽浮层或桌宠时的回调。
    :param on_transparent_preview: 拖拽过程中实时预览透明背景时的回调。
    :param id: 控件 ID。
    """

    ALLOW_SELECT = False
    can_focus = False

    DEFAULT_CSS = """
    FloatingMascotOverlay {
        layer: mascot-float;
        overlay: screen;
        border: round $panel;
        background: $surface;
        padding: 0;
    }
    FloatingMascotOverlay:hover,
    FloatingMascotOverlay.-dragging,
    FloatingMascotOverlay.-resizing {
        border: round $primary;
    }
    FloatingMascotOverlay.-dock-ready {
        border: heavy $accent;
    }
    FloatingMascotOverlay.-pet-mode {
        border: none;
        background: transparent;
    }
    FloatingMascotOverlay.-pet-mode:hover {
        border: none;
    }
    FloatingMascotOverlay.-pet-mode > #mascot-float-header {
        display: none;
    }
    FloatingMascotOverlay.-pet-ready {
        border: dashed $accent;
        background: transparent;
    }
    FloatingMascotOverlay.-pet-mode.-dragging {
        border: dashed $accent;
        background: transparent;
    }
    FloatingMascotOverlay.-pet-mode.-dragging > #mascot-float-header {
        display: block;
    }
    FloatingMascotOverlay > #mascot-float-header {
        dock: top;
        height: 1;
        width: 1fr;
        background: $panel;
        color: $text-muted;
        padding: 0 1;
    }
    FloatingMascotOverlay:hover > #mascot-float-header {
        background: $primary 25%;
        color: $text;
    }
    FloatingMascotOverlay.-dragging > #mascot-float-header {
        background: $accent;
        color: $background;
        text-style: bold;
    }
    FloatingMascotOverlay > #mascot-float-header > .dock-pane-title {
        width: 1fr;
        height: 1;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    FloatingMascotOverlay > #mascot-float-header > .dock-pane-action {
        width: auto;
        height: 1;
        margin-left: 1;
        color: $text-muted;
    }
    FloatingMascotOverlay > #mascot-float-header > .dock-pane-action:hover {
        color: $text;
        text-style: bold;
    }
    """

    def __init__(
        self,
        title: str,
        *,
        close_label: str = "×",
        on_close: Callable[[], None] | None = None,
        on_clamp_geometry: Callable[[int, int, int, int], tuple[int, int, int, int]] | None = None,
        on_geometry_changed: Callable[[int, int, int, int], None] | None = None,
        on_drag_probe: Callable[[int, int], tuple[DockWorkspace, str, layout_tree.DropZone, layout_tree.Rect] | None]
        | None = None,
        on_dock_drop: Callable[[DockWorkspace, str, layout_tree.DropZone], None] | None = None,
        on_check_bottom_pet: Callable[[int, int, int, int, int, int], bool] | None = None,
        on_pet_mode_changed: Callable[[bool, int, int, int, int], None] | None = None,
        on_pet_click: Callable[[bool], None] | None = None,
        on_pet_drag_start: Callable[[], None] | None = None,
        on_pet_drag_end: Callable[[], None] | None = None,
        on_transparent_preview: Callable[[bool], None] | None = None,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self._title = title
        self._close_label = close_label
        self._on_close = on_close
        self._on_clamp_geometry = on_clamp_geometry
        self._on_geometry_changed = on_geometry_changed
        self._on_drag_probe = on_drag_probe
        self._on_dock_drop = on_dock_drop
        self._on_check_bottom_pet = on_check_bottom_pet
        self._on_pet_mode_changed = on_pet_mode_changed
        self._on_pet_click = on_pet_click
        self._on_pet_drag_start = on_pet_drag_start
        self._on_pet_drag_end = on_pet_drag_end
        self._on_transparent_preview = on_transparent_preview
        self._float_x = 0
        self._float_y = 1
        self._float_w = 30
        self._float_h = 16
        self._pet_mode: bool = False
        self._pending_pet: bool = False
        self._drag_mode: str = ""
        self._press_origin: tuple[int, int] = (0, 0)
        self._last_pet_click_at: float = 0.0
        self._grab_offset: tuple[int, int] = (0, 0)
        self._resize_origin: tuple[int, int, int, int] = (0, 0, 30, 16)
        self._preview_ws: DockWorkspace | None = None
        self._pending_dock: tuple[DockWorkspace, str, layout_tree.DropZone, layout_tree.Rect] | None = None

    def compose(self) -> ComposeResult:
        """初始化浮层顶部可拖拽标题栏与关闭按钮。"""
        with Horizontal(id="mascot-float-header"):
            title_widget = Static(
                plain_text(self._formatted_title(self._title)),
                id="mascot-float-title",
                classes="dock-pane-title mascot-title",
                markup=False,
            )
            set_text_selection(title_widget, False)
            yield title_widget
            close_widget = Static(
                plain_text(self._close_label),
                id="mascot-float-close",
                classes="dock-pane-action",
                markup=False,
            )
            set_text_selection(close_widget, False)
            yield close_widget

    def on_mount(self) -> None:
        """挂载时根据当前模式绘制边框角标并应用初始几何坐标。"""
        self.border_subtitle = "" if self._pet_mode else "◢"
        self.styles.border_subtitle_align = "right"
        self._apply_styles()

    @staticmethod
    def _formatted_title(text: str) -> str:
        return f"≡ {text}" if text else "≡"

    @property
    def geometry(self) -> tuple[int, int, int, int]:
        """返回浮层当前 ``(x, y, width, height)`` 屏幕几何参数。"""
        return self._float_x, self._float_y, self._float_w, self._float_h

    @property
    def pet_mode(self) -> bool:
        """返回浮层当前是否处于底部透明桌宠模式。"""
        return self._pet_mode

    @property
    def is_interacting(self) -> bool:
        """返回浮层当前是否正在执行鼠标拖拽或缩放操作。"""
        return bool(self._drag_mode)

    def set_pet_mode(self, active: bool) -> None:
        """切换浮层的底部透明桌宠外观与无边框状态。"""
        flag = bool(active)
        self._pet_mode = flag
        self.set_class(flag, "-pet-mode")
        if mounted(self):
            self.border_subtitle = "" if flag else "◢"

    def set_title(self, title: str) -> None:
        """更新浮层标题栏显示文本。"""
        self._title = title
        if not self._drag_mode:
            self._set_header_text(self._formatted_title(self._title))

    def _set_header_text(self, text: str) -> None:
        if not mounted(self):
            return
        try:
            widget = self.query_one("#mascot-float-title", Static)
        except Exception:  # noqa: BLE001 - 标题控件尚未挂载时跳过刷新。
            return
        widget.update(plain_text(text))

    def _apply_styles(self) -> None:
        self.styles.offset = (self._float_x, self._float_y)
        self.styles.width = self._float_w
        self.styles.height = self._float_h

    def apply_geometry(self, x: int, y: int, width: int, height: int) -> tuple[int, int, int, int]:
        """裁剪并应用新的浮层位置与尺寸。"""
        if self._on_clamp_geometry is not None:
            x, y, width, height = self._on_clamp_geometry(x, y, width, height)
        self._float_x, self._float_y, self._float_w, self._float_h = int(x), int(y), int(width), int(height)
        self._apply_styles()
        return self.geometry

    @staticmethod
    def _pointer_xy(event: events.MouseEvent) -> tuple[int, int]:
        sx = event.screen_x if event.screen_x is not None else event.x
        sy = event.screen_y if event.screen_y is not None else event.y
        return int(sx), int(sy)

    def _clear_dock_preview(self) -> None:
        if self._preview_ws is not None:
            self._preview_ws.clear_external_preview()
            self._preview_ws = None
        self._pending_dock = None
        self.remove_class("-dock-ready")

    def _set_pet_preview(self, active: bool) -> None:
        self._pending_pet = bool(active)
        self.set_class(self._pending_pet, "-pet-ready")
        if self._on_transparent_preview is not None:
            self._on_transparent_preview(self._pending_pet)

    def _hit_mode(self, event: events.MouseDown) -> str:
        sx, sy = self._pointer_xy(event)
        target: Widget | None = event.widget
        try:
            hit_widget, _ = self.screen.get_widget_at(sx, sy)
            target = hit_widget
        except Exception:  # noqa: BLE001 - 坐标越界或脱离屏幕栈时回退至事件目标控件。
            pass
        if self._pet_mode:
            if target is not None and target.id == "mascot-float-close":
                return "close"
            return "pet-pending"
        if isinstance(target, PixelCanvas):
            return ""
        if target is not None and target.id == "mascot-float-close":
            return "close"
        reg = self.region
        lx = sx - int(reg.x)
        ly = sy - int(reg.y)
        w = int(reg.width)
        h = int(reg.height)
        if lx >= w - 2 and ly >= h - 2:
            return "resize-se"
        if lx == w - 1 and 0 < ly < h:
            return "resize-e"
        if ly == h - 1 and 0 < lx < w:
            return "resize-s"
        if ly <= 1 or (target is not None and target.id in ("mascot-float-header", "mascot-float-title")):
            return "move"
        return ""

    def on_mouse_down(self, event: events.MouseDown) -> None:
        """处理标题栏拖拽移动、直接拖拽桌宠、边框拖拽缩放与关闭按钮点击。"""
        if event.button != 1:
            return
        mode = self._hit_mode(event)
        if not mode:
            return
        if mode == "close":
            if self._on_close is not None:
                self._on_close()
            event.stop()
            return
        sx, sy = self._pointer_xy(event)
        self._drag_mode = mode
        self._pending_pet = self._pet_mode
        try:
            clear_selection = getattr(self.screen, "clear_selection", None)
        except Exception:  # noqa: BLE001 - 脱离屏幕栈时跳过清理选择。
            clear_selection = None
        if callable(clear_selection):
            clear_selection()
        if mode == "pet-pending":
            self._press_origin = (sx, sy)
            self._grab_offset = (sx - self._float_x, sy - self._float_y)
        elif mode == "move":
            self._grab_offset = (sx - self._float_x, sy - self._float_y)
            self.add_class("-dragging")
            self._set_header_text(i18n.t("cli.tui.dock.dragging_header", title=self._title))
            if self._on_pet_drag_start is not None:
                self._on_pet_drag_start()
        else:
            self._resize_origin = (sx, sy, self._float_w, self._float_h)
            self.add_class("-resizing")
        self.capture_mouse()
        event.prevent_default()
        event.stop()

    def on_mouse_move(self, event: events.MouseMove) -> None:
        """拖拽期间实时更新浮层位置或尺寸，并在底部或边缘触发桌宠与停靠预览。"""
        if not self._drag_mode:
            return
        sx, sy = self._pointer_xy(event)
        if self._drag_mode == "pet-pending":
            if abs(sx - self._press_origin[0]) + abs(sy - self._press_origin[1]) < 2:
                event.stop()
                return
            self._drag_mode = "move"
            self.add_class("-dragging")
            self._set_header_text(i18n.t("cli.tui.dock.dragging_header", title=self._title))
            if self._on_pet_drag_start is not None:
                self._on_pet_drag_start()
        if self._drag_mode == "move":
            next_x = sx - self._grab_offset[0]
            next_y = sy - self._grab_offset[1]
            self.apply_geometry(next_x, next_y, self._float_w, self._float_h)
            resolved = self._on_drag_probe(sx, sy) if self._on_drag_probe is not None else None
            hits_nav = resolved is not None and resolved[1] == "nav"
            in_bottom_pet = (
                not hits_nav
                and self._on_check_bottom_pet is not None
                and self._on_check_bottom_pet(self._float_x, self._float_y, self._float_w, self._float_h, sx, sy)
            )
            if in_bottom_pet:
                self._clear_dock_preview()
                self._set_pet_preview(True)
                self._set_header_text(i18n.t("cli.tui.dock.floating_pet_header"))
            elif resolved is not None:
                self._set_pet_preview(False)
                target_ws, _, zone, p_rect = resolved
                if self._preview_ws is not None and self._preview_ws is not target_ws:
                    self._preview_ws.clear_external_preview()
                self._preview_ws = target_ws
                self._pending_dock = resolved
                target_ws.set_external_preview(self._title, zone, p_rect)
                self.add_class("-dock-ready")
                zone_label = i18n.t(_DROP_ZONE_KEYS[zone])
                self._set_header_text(i18n.t("cli.tui.dock.floating_dock_header", zone=zone_label))
            else:
                self._clear_dock_preview()
                self._set_pet_preview(False)
                self._set_header_text(i18n.t("cli.tui.dock.dragging_header", title=self._title))
            event.stop()
            return

        ox, oy, ow, oh = self._resize_origin
        next_w = ow + (sx - ox) if self._drag_mode in ("resize-e", "resize-se") else ow
        next_h = oh + (sy - oy) if self._drag_mode in ("resize-s", "resize-se") else oh
        self.apply_geometry(self._float_x, self._float_y, next_w, next_h)
        event.stop()

    def _finish_interaction(self, *, commit: bool) -> None:
        if not self._drag_mode:
            return
        mode = self._drag_mode
        pending = self._pending_dock if commit else None
        pending_pet = self._pending_pet if commit else self._pet_mode
        self._drag_mode = ""
        self._pending_pet = False
        self._clear_dock_preview()
        self.remove_class("-dragging")
        self.remove_class("-resizing")
        self.remove_class("-pet-ready")
        self._set_header_text(self._formatted_title(self._title))
        self.release_mouse()
        if mode == "pet-pending":
            if commit and self._on_pet_click is not None:
                now = time.monotonic()
                is_double = (now - self._last_pet_click_at) <= 0.45
                self._last_pet_click_at = 0.0 if is_double else now
                self._on_pet_click(is_double)
            return
        if not commit:
            if self._on_transparent_preview is not None:
                self._on_transparent_preview(self._pet_mode)
            if mode == "move" and self._on_pet_drag_end is not None:
                self._on_pet_drag_end()
            return
        if mode == "move" and pending is not None and self._on_dock_drop is not None:
            if self._on_transparent_preview is not None:
                self._on_transparent_preview(False)
            self._on_dock_drop(pending[0], pending[1], pending[2])
            return
        if mode == "move" and pending_pet != self._pet_mode and self._on_pet_mode_changed is not None:
            self._on_pet_mode_changed(pending_pet, self._float_x, self._float_y, self._float_w, self._float_h)
            if self._on_pet_drag_end is not None:
                self._on_pet_drag_end()
            return
        if self._on_transparent_preview is not None:
            self._on_transparent_preview(self._pet_mode)
        if self._on_geometry_changed is not None:
            self._on_geometry_changed(self._float_x, self._float_y, self._float_w, self._float_h)
        if mode == "move" and self._on_pet_drag_end is not None:
            self._on_pet_drag_end()

    def on_mouse_up(self, event: events.MouseUp) -> None:
        """松开左键时提交浮层坐标、尺寸、桌宠切换或吸附停靠结果。"""
        if not self._drag_mode:
            return
        self._finish_interaction(commit=True)
        event.stop()

    def on_mouse_release(self, event: events.MouseRelease) -> None:
        """指针捕获意外中断时取消未提交的浮层拖拽或缩放。"""
        self._finish_interaction(commit=False)

    def on_unmount(self) -> None:
        """卸载时取消当前未完成的浮层交互并释放指针捕获。"""
        self._finish_interaction(commit=False)
        try:
            if self.app.mouse_captured is self:
                self.release_mouse()
        except Exception:  # noqa: BLE001 - 退出阶段无活跃应用时忽略指针释放。
            return


def load_page_layout(
    widget: Widget,
    workspace_id: str,
    default_tree: layout_tree.DockNode,
) -> layout_tree.DockNode:
    """从所属应用读取指定页面工作区的持久化布局树，缺失或无效时返回默认布局。

    :param widget: 页面控件实例。
    :param workspace_id: 工作区标识。
    :param default_tree: 默认布局树根节点。
    :return: 初始布局树。
    """
    try:
        app = widget.app
    except Exception:  # noqa: BLE001 - 独立构造控件未挂载至应用时使用默认布局。
        return default_tree
    loader = getattr(app, "load_workspace_layout", None)
    if not callable(loader):
        return default_tree
    saved = loader(workspace_id, layout_tree.collect_leaf_ids(default_tree))
    return saved if saved is not None else default_tree


def save_page_layout(
    widget: Widget,
    workspace_id: str,
    tree: layout_tree.DockNode,
    default_tree: layout_tree.DockNode,
) -> None:
    """通过所属应用保存指定页面工作区的布局树。

    :param widget: 页面控件实例。
    :param workspace_id: 工作区标识。
    :param tree: 当前布局树。
    :param default_tree: 默认布局树。
    """
    try:
        app = widget.app
    except Exception:  # noqa: BLE001 - 独立构造控件未挂载至应用时跳过持久化。
        return
    saver = getattr(app, "save_workspace_layout", None)
    if callable(saver):
        saver(workspace_id, tree, default_tree)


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
