"""支持原生终端图形协议、实色块与半块字符渲染的像素画布控件。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from rich.cells import get_character_cell_size
from rich.color import Color
from rich.segment import Segment
from rich.style import Style

from akaribot.cli.tui._compat.base import (
    Region,
    Strip,
    Widget,
    _DOCK_OVERLAYS,
    _ToastWidget,
    events,
)
from akaribot.cli.tui._compat.dock import DockDragGhost, DockDropPreview
from akaribot.cli.tui.terminal_graphics import (
    compute_native_cell_box,
    detect_cell_aspect_ratio,
    encode_kitty_clear,
    encode_native_frame,
    wrap_positioned_sequence,
)


def _floating_overlay_type() -> type[Widget]:
    from akaribot.cli.tui._compat.mascot_overlay import FloatingMascotOverlay

    return FloatingMascotOverlay


_CANVAS_KEYS = frozenset(
    {"enter", "space", "f", "m", "p", "plus", "equals_sign", "minus", "0", "escape", "left", "right"}
)
_UNSET: Any = object()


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
            if isinstance(ancestor, _floating_overlay_type()):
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
            if isinstance(ancestor, _floating_overlay_type()) and (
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
