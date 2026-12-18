"""Textual 兼容实现基础导出、终端宽度计算、主题、资源加载与通用交互辅助。"""

from __future__ import annotations

import asyncio
import importlib
import importlib.resources
import logging
import time
import weakref
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from rich.cells import cell_len, chop_cells, get_character_cell_size
from rich.color import Color
from rich.markup import escape as _rich_escape
from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual import events, on, work
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.css.stylesheet import Stylesheet
from textual.geometry import NULL_OFFSET, NULL_SPACING, Region, Size
from textual.keys import format_key
from textual.layout import ArrangeResult, Layout, WidgetPlacement
from textual.pilot import Pilot
from textual.reactive import reactive
from textual.screen import Screen
from textual.strip import Strip
from textual.theme import Theme
from textual.widget import Widget
from textual.widgets import Button, Checkbox, Footer, Header, Input, Label, ListItem, ListView, ProgressBar, Static
from textual.worker import WorkerFailed

try:
    from textual.widgets._toast import Toast as _ToastWidget
except Exception:  # noqa: BLE001 - 兼容未提供内部 Toast 类的 Textual 版本。
    _ToastWidget = None

from akaribot.cli import i18n
from akaribot.cli.invocation import is_interactive_terminal

_logger = logging.getLogger("akaribot.cli.tui._compat")
_DOCK_OVERLAYS: weakref.WeakSet[Widget] = weakref.WeakSet()

__all__ = [
    "AKARI_DARK_PALETTE",
    "AKARI_LIGHT_PALETTE",
    "AKARI_THEME_DARK",
    "AKARI_THEME_LIGHT",
    "CONFIRM_DEBOUNCE_SECONDS",
    "KEY_ALIASES",
    "NULL_OFFSET",
    "NULL_SPACING",
    "TEXTUAL_PIN",
    "App",
    "ArrangeResult",
    "Binding",
    "BindingType",
    "Button",
    "Checkbox",
    "Color",
    "ComposeResult",
    "Footer",
    "Grid",
    "Header",
    "Horizontal",
    "Input",
    "Label",
    "Layout",
    "ListItem",
    "ListView",
    "NoMatches",
    "PendingConfirm",
    "Pilot",
    "ProgressBar",
    "Region",
    "Screen",
    "Segment",
    "Size",
    "Static",
    "Strip",
    "Style",
    "Stylesheet",
    "Text",
    "Theme",
    "Vertical",
    "VerticalScroll",
    "Widget",
    "WidgetPlacement",
    "WorkerFailed",
    "align_rows",
    "bind",
    "bindings",
    "build_theme",
    "cell_width",
    "check_textual_version",
    "column_width",
    "display_width",
    "escape_markup",
    "events",
    "fit_cells",
    "focus_first",
    "focus_now",
    "format_key",
    "highlight_row",
    "highlighted_index",
    "install_akari_themes",
    "is_interactive_terminal",
    "key_display",
    "key_hint",
    "load_stylesheet",
    "mounted",
    "notify",
    "on",
    "pad_cells",
    "parse_stylesheet",
    "plain_text",
    "pop_screen",
    "progress_phase",
    "progress_reset",
    "push_screen",
    "reactive",
    "read_resource_text",
    "rebuild_rows",
    "resource_inventory",
    "set_text_selection",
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


def pop_screen(app: App[Any]) -> Any:
    """弹出当前页面。"""
    return app.pop_screen()


def widget_cells(widget: Widget) -> tuple[int, int]:
    """返回控件宽度和高度，单位分别为终端列和行。"""
    size = widget.size
    return int(size.width), int(size.height)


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
