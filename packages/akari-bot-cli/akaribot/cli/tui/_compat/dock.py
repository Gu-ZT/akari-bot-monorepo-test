"""平铺停靠工作区、可拖拽分隔手柄、内容框与页面布局持久化辅助。"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from rich.segment import Segment

from akaribot.cli import i18n
from akaribot.cli.tui import layout_tree
from akaribot.cli.tui._compat.base import (
    NULL_OFFSET,
    NULL_SPACING,
    ArrangeResult,
    ComposeResult,
    Horizontal,
    Layout,
    Region,
    Size,
    Static,
    Strip,
    Vertical,
    Widget,
    WidgetPlacement,
    _DOCK_OVERLAYS,
    display_width,
    events,
    mounted,
    plain_text,
    set_text_selection,
)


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

    def set_default_tree(
        self,
        default_tree: layout_tree.DockNode,
        *,
        initial_tree: layout_tree.DockNode | None = None,
    ) -> None:
        """更新默认布局树与当前布局树并刷新布局，供延迟挂载内容框后使用。

        :param default_tree: 新的默认布局树根节点。
        :param initial_tree: 新的当前布局树根节点，省略时与默认布局树相同。
        """
        self._default_tree = default_tree
        self._tree = initial_tree if initial_tree is not None else default_tree
        self._relayout()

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
