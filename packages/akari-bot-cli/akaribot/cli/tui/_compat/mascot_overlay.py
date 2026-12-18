"""脱离平铺布局的独立角色自由浮层与底部透明桌宠容器。"""

from __future__ import annotations

import time
from collections.abc import Callable

from akaribot.cli import i18n
from akaribot.cli.tui import layout_tree
from akaribot.cli.tui._compat.base import (
    ComposeResult,
    Horizontal,
    Static,
    Vertical,
    Widget,
    events,
    mounted,
    plain_text,
    set_text_selection,
)
from akaribot.cli.tui._compat.dock import _DROP_ZONE_KEYS, DockWorkspace
from akaribot.cli.tui._compat.pixel_canvas import PixelCanvas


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
