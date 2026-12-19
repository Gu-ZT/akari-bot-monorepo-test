"""平铺内容框布局树、拖放重新排列、缩放与布局持久化测试。"""

from __future__ import annotations

import time
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from akaribot.cli import i18n
from akaribot.cli.tui import _compat as compat
from akaribot.cli.tui import layout_tree, mascot, selfcheck, slots
from akaribot.cli.tui.app import TuiApp
from akaribot.cli.tui.modules import ModuleRecord, StaticModuleSource
from akaribot.cli.tui_prefs import TuiPrefsStore
from akaribot.testing import Tester, func_case


def _use_cli_locale() -> None:
    i18n.build_locale_snapshot(list(i18n.SUPPORTED_LOCALES), [i18n.locales_dir()], "akaribot-cli")
    i18n.connect_locale_snapshot("akaribot-cli")


def _module_source() -> StaticModuleSource:
    record = ModuleRecord(name="dice", dist="akari-bot-module-dice", version="1.0.0", state="installed")
    return StaticModuleSource(records=[record], available=[record])


def _base_sources(**overrides: Any) -> dict[str, Any]:
    sources = selfcheck.self_check_sources()
    sources.update(overrides)
    return sources


def _test_layout_tree_geometry_and_pruning() -> bool:
    tree = layout_tree.DockSplit(
        "root",
        "x",
        0.2,
        layout_tree.DockLeaf("nav"),
        layout_tree.DockSplit(
            "main",
            "x",
            0.74,
            layout_tree.DockLeaf("content"),
            layout_tree.DockLeaf("mascot"),
        ),
        fixed_first=18,
    )
    constraints = {
        "nav": layout_tree.PaneConstraints(16, 6),
        "content": layout_tree.PaneConstraints(44, 10),
        "mascot": layout_tree.PaneConstraints(27, 14),
    }
    plan = layout_tree.compute_layout(tree, 120, 34, constraints, {"nav", "content", "mascot"}, splitter_size=1)
    wide_ok = (
        plan.panes["nav"] == layout_tree.Rect(0, 0, 18, 34)
        and plan.panes["content"].x == 19
        and plan.panes["mascot"].right == 120
        and plan.panes["content"].width + plan.panes["mascot"].width + 1 == 101
        and len(plan.splitters) == 2
        and plan.splitters[0].axis == "x"
    )

    pruned = layout_tree.compute_layout(tree, 80, 22, constraints, {"nav", "content"}, splitter_size=0)
    pruned_ok = (
        pruned.panes == {"nav": layout_tree.Rect(0, 0, 18, 22), "content": layout_tree.Rect(18, 0, 62, 22)}
        and pruned.splitters == ()
    )

    tight = layout_tree.compute_layout(tree, 50, 22, constraints, {"nav", "content"}, splitter_size=1)
    tight_ok = tight.panes["nav"].width + tight.panes["content"].width + 1 == 50 and tight.panes["nav"].width >= 1

    fixed_second_tree = layout_tree.DockSplit(
        "s",
        "y",
        0.5,
        layout_tree.DockLeaf("top"),
        layout_tree.DockLeaf("bottom"),
        fixed_second=7,
    )
    y_plan = layout_tree.compute_layout(
        fixed_second_tree,
        80,
        24,
        {"top": layout_tree.PaneConstraints(10, 4), "bottom": layout_tree.PaneConstraints(10, 3)},
        {"top", "bottom"},
        splitter_size=1,
    )
    y_ok = (
        y_plan.panes["bottom"] == layout_tree.Rect(0, 17, 80, 7)
        and y_plan.panes["top"] == layout_tree.Rect(0, 0, 80, 16)
        and len(y_plan.splitters) == 1
        and y_plan.splitters[0].axis == "y"
    )
    return wide_ok and pruned_ok and tight_ok and y_ok


def _test_layout_tree_move_resize_and_reset() -> bool:
    default_tree = layout_tree.DockSplit(
        "shell-nav",
        "x",
        0.16,
        layout_tree.DockLeaf("nav"),
        layout_tree.DockSplit(
            "shell-main",
            "x",
            0.74,
            layout_tree.DockLeaf("content"),
            layout_tree.DockLeaf("mascot"),
        ),
        fixed_first=18,
    )
    expected_leaves = {"nav", "content", "mascot"}

    swapped = layout_tree.move_pane(default_tree, "nav", "mascot", "center")
    swap_ok = (
        set(layout_tree.collect_leaf_ids(swapped)) == expected_leaves
        and isinstance(swapped, layout_tree.DockSplit)
        and swapped.first == layout_tree.DockLeaf("mascot")
        and swapped.fixed_first == 0
    )

    # 拖拽至工作区 4 条边缘通栏停靠，可将 3 栏并排直接重组为“独占整行 + 2 栏并排”。
    root_bottom = layout_tree.move_pane(default_tree, "mascot", "", "root_bottom")
    root_top = layout_tree.move_pane(default_tree, "mascot", "", "root_top")
    root_left = layout_tree.move_pane(root_bottom, "mascot", "", "root_left")
    root_right = layout_tree.move_pane(root_bottom, "mascot", "", "root_right")
    root_dock_ok = (
        isinstance(root_bottom, layout_tree.DockSplit)
        and root_bottom.axis == "y"
        and root_bottom.second == layout_tree.DockLeaf("mascot")
        and set(layout_tree.collect_leaf_ids(root_bottom.first)) == {"nav", "content"}
        and layout_tree.is_root_dock_noop(root_bottom, "mascot", "root_bottom")
        and layout_tree.move_pane(root_bottom, "mascot", "", "root_bottom") == root_bottom
        and isinstance(root_top, layout_tree.DockSplit)
        and root_top.axis == "y"
        and root_top.first == layout_tree.DockLeaf("mascot")
        and isinstance(root_left, layout_tree.DockSplit)
        and root_left.axis == "x"
        and root_left.first == layout_tree.DockLeaf("mascot")
        and isinstance(root_right, layout_tree.DockSplit)
        and root_right.axis == "x"
        and root_right.second == layout_tree.DockLeaf("mascot")
    )

    # 固定窄列沿同轴拆分以及高度较小的纵向条带横向拆分时自动解除固定约束。
    split_fixed_col = layout_tree.move_pane(default_tree, "mascot", "nav", "right")
    dev_like = layout_tree.DockSplit(
        "dev-root",
        "y",
        0.85,
        layout_tree.DockSplit("dev-upper", "y", 0.62, layout_tree.DockLeaf("packages"), layout_tree.DockLeaf("output")),
        layout_tree.DockLeaf("detail"),
        fixed_second=3,
    )
    split_thin_row = layout_tree.move_pane(dev_like, "output", "detail", "right")
    fixed_release_ok = (
        isinstance(split_fixed_col, layout_tree.DockSplit)
        and split_fixed_col.fixed_first == 0
        and isinstance(split_thin_row, layout_tree.DockSplit)
        and split_thin_row.fixed_second == 0
    )

    docked_bottom = layout_tree.move_pane(default_tree, "mascot", "nav", "bottom")
    bottom_ok = (
        set(layout_tree.collect_leaf_ids(docked_bottom)) == expected_leaves
        and layout_tree.pane_axis_to_peer(docked_bottom, "mascot", "nav") == "y"
        and layout_tree.pane_axis_to_peer(docked_bottom, "mascot", "content") == "x"
    )

    docked_left = layout_tree.move_pane(default_tree, "mascot", "content", "left")
    docked_top = layout_tree.move_pane(default_tree, "mascot", "content", "top")
    docked_right = layout_tree.move_pane(docked_left, "mascot", "content", "right")
    zones_ok = (
        set(layout_tree.collect_leaf_ids(docked_left)) == expected_leaves
        and set(layout_tree.collect_leaf_ids(docked_top)) == expected_leaves
        and set(layout_tree.collect_leaf_ids(docked_right)) == expected_leaves
        and layout_tree.pane_axis_to_peer(docked_top, "mascot", "content") == "y"
    )

    noop_ok = (
        layout_tree.move_pane(default_tree, "nav", "nav", "left") == default_tree
        and layout_tree.move_pane(default_tree, "missing", "nav", "left") == default_tree
    )

    resized = layout_tree.resize_split(default_tree, "shell-main", 0.55)
    found = layout_tree.find_pane_split(resized, "mascot")
    resize_ok = found is not None and abs(found[0].ratio - 0.55) < 1e-6 and found[1] is False

    adjusted = layout_tree.adjust_pane_split(default_tree, "mascot", 0.05)
    adj_found = layout_tree.find_pane_split(adjusted, "mascot")
    adjust_ok = adj_found is not None and abs(adj_found[0].ratio - 0.69) < 1e-6

    reset = layout_tree.reset_split(resized, "shell-main", default_tree)
    reset_ok = reset == default_tree

    # 外部可跨区停靠内容框的插入、移除与接近正方形的初始分割比例计算。
    page_tree = layout_tree.DockSplit(
        "p-root",
        "y",
        0.35,
        layout_tree.DockLeaf("instances"),
        layout_tree.DockLeaf("fields"),
    )
    inserted = layout_tree.insert_pane(page_tree, "mascot", "fields", "right", ratio=0.72)
    inserted_root = layout_tree.insert_pane(page_tree, "mascot", "", "root_bottom", ratio=0.62)
    removed = layout_tree.remove_pane(inserted, "mascot")
    sq_right = mascot.mascot_split_ratio(120, 15, "right")
    sq_bottom = mascot.mascot_split_ratio(28, 36, "bottom")
    portable_tree_ok = (
        set(layout_tree.collect_leaf_ids(inserted)) == {"instances", "fields", "mascot"}
        and layout_tree.pane_axis_to_peer(inserted, "fields", "mascot") == "x"
        and layout_tree.pane_axis_to_peer(inserted, "instances", "mascot") == "y"
        and isinstance(inserted_root, layout_tree.DockSplit)
        and inserted_root.second == layout_tree.DockLeaf("mascot")
        and removed == page_tree
        and 0.50 <= sq_right <= 0.78
        and 0.50 <= sq_bottom <= 0.72
    )
    return (
        swap_ok
        and root_dock_ok
        and fixed_release_ok
        and bottom_ok
        and zones_ok
        and noop_ok
        and resize_ok
        and adjust_ok
        and reset_ok
        and portable_tree_ok
    )


def _test_layout_tree_drop_zones_and_serialization() -> bool:
    rect = layout_tree.Rect(10, 10, 40, 20)
    zones_ok = (
        layout_tree.detect_drop_zone(rect, 12, 20) == "left"
        and layout_tree.detect_drop_zone(rect, 48, 20) == "right"
        and layout_tree.detect_drop_zone(rect, 30, 11) == "top"
        and layout_tree.detect_drop_zone(rect, 30, 28) == "bottom"
        and layout_tree.detect_drop_zone(rect, 30, 20) == "center"
    )
    short_wide = layout_tree.Rect(0, 0, 88, 6)
    short_wide_ok = (
        layout_tree.detect_drop_zone(short_wide, 4, 3) == "left"
        and layout_tree.detect_drop_zone(short_wide, 83, 3) == "right"
        and layout_tree.detect_drop_zone(short_wide, 44, 0) == "top"
        and layout_tree.detect_drop_zone(short_wide, 44, 5) == "bottom"
        and layout_tree.detect_drop_zone(short_wide, 44, 3) == "center"
    )
    ws_rect = layout_tree.Rect(0, 1, 120, 34)
    root_zones_ok = (
        layout_tree.detect_root_drop_zone(ws_rect, 60, 0) == "root_top"
        and layout_tree.detect_root_drop_zone(ws_rect, 60, 1) == "root_top"
        and layout_tree.detect_root_drop_zone(ws_rect, 60, 1, allow_top_rim=False) is None
        and layout_tree.detect_root_drop_zone(ws_rect, 60, 34) == "root_bottom"
        and layout_tree.detect_root_drop_zone(ws_rect, 60, 36) == "root_bottom"
        and layout_tree.detect_root_drop_zone(ws_rect, 60, 32, bottom_rim_rows=3) == "root_bottom"
        and layout_tree.detect_root_drop_zone(ws_rect, 1, 18) == "root_left"
        and layout_tree.detect_root_drop_zone(ws_rect, 118, 18) == "root_right"
        and layout_tree.detect_root_drop_zone(ws_rect, 60, 18) is None
    )
    previews = [
        layout_tree.preview_rect(rect, zone)
        for zone in ("left", "right", "top", "bottom", "center", "root_left", "root_right", "root_top", "root_bottom")
    ]
    preview_ok = (
        all(
            item.x >= rect.x and item.y >= rect.y and item.right <= rect.right and item.bottom <= rect.bottom
            for item in previews
        )
        and layout_tree.preview_rect(rect, "root_bottom").width == rect.width
        and layout_tree.preview_rect(rect, "root_top").width == rect.width
        and layout_tree.preview_rect(rect, "root_left").height == rect.height
        and layout_tree.preview_rect(rect, "root_right").height == rect.height
    )

    tree = layout_tree.DockSplit(
        "root",
        "x",
        0.22,
        layout_tree.DockLeaf("a"),
        layout_tree.DockSplit("sub", "y", 0.6, layout_tree.DockLeaf("b"), layout_tree.DockLeaf("c"), fixed_second=5),
        fixed_first=20,
    )
    payload = layout_tree.serialize_tree(tree)
    restored = layout_tree.deserialize_tree(payload, {"a", "b", "c"})
    no_center_ok = layout_tree.detect_drop_zone(rect, 30, 20, allow_center=False) in ("left", "right", "top", "bottom")
    roundtrip_ok = restored == tree
    optional_payload = layout_tree.serialize_tree(layout_tree.insert_pane(tree, "mascot", "c", "right"))
    optional_ok = (
        layout_tree.deserialize_tree(optional_payload, {"a", "b", "c"}, optional_ids={"mascot"}) is not None
        and layout_tree.deserialize_tree(payload, {"a", "b", "c"}, optional_ids={"mascot"}) == tree
        and layout_tree.deserialize_tree(optional_payload, {"a", "b", "c"}) is None
    )
    invalid_ok = (
        layout_tree.deserialize_tree(payload, {"a", "b"}) is None
        and layout_tree.deserialize_tree(payload, {"a", "b", "c", "d"}) is None
        and layout_tree.deserialize_tree({"type": "split", "axis": "z"}, {"a", "b"}) is None
        and layout_tree.deserialize_tree("broken", {"a"}) is None
    )
    return (
        zones_ok
        and no_center_ok
        and short_wide_ok
        and root_zones_ok
        and preview_ok
        and roundtrip_ok
        and optional_ok
        and invalid_ok
    )


async def _drag_pane(pilot: compat.Pilot, pane: compat.DockPane, target_x: int, target_y: int) -> bool:
    header = pane.header
    if header is None or not header.display:
        return False
    sx = header.region.x + 2
    sy = header.region.y
    await pilot.mouse_down(None, offset=(sx, sy))
    await pilot.hover(None, offset=(target_x, target_y))
    await pilot.pause()
    return True


async def _test_shell_drag_redock_adaptive_mascot_and_persistence() -> bool:
    with TemporaryDirectory(prefix="akari-dock-shell-") as raw:
        store = TuiPrefsStore(Path(raw) / "tui.toml")
        app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_provider=slots.load_mascot_slot(seed=7),
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(app, size=(140, 38)) as pilot:
            await pilot.pause()
            shell = app.shell_workspace()
            dock = app.mascot_dock()
            if shell is None or dock is None or not dock.display:
                return False
            pane_nav = shell.pane("nav")
            pane_content = shell.pane("content")
            pane_mascot = shell.pane("mascot")
            if pane_nav is None or pane_content is None or pane_mascot is None:
                return False

            no_tooltips = all(widget.tooltip is None for widget in app.query("#shell *"))
            default_width_ok = (
                pane_mascot.region.x > pane_content.region.x
                and pane_mascot.region.width >= 27
                and dock.pixel_size >= 25
            )

            # 拖拽角色框标题栏至导航框下方边缘，验证拖拽浮层、源框高亮、停靠预览与重新排列结果。
            target_x = pane_nav.region.x + pane_nav.region.width // 2
            target_y = pane_nav.region.bottom - 2
            started = await _drag_pane(pilot, pane_mascot, target_x, target_y)
            preview = shell.query_one(compat.DockDropPreview)
            ghost = shell.query_one(compat.DockDragGhost)
            mascot_header = pane_mascot.header
            preview_text = str(preview.render())
            ghost_text = str(ghost.render())
            preview_ok = (
                started
                and not app.screen.selections
                and preview.display
                and ghost.display
                and ghost.tooltip is None
                and pane_mascot.has_class("-drag-source")
                and mascot_header is not None
                and mascot_header.has_class("-dragging")
                and i18n.t("cli.tui.dock.zone_bottom") in preview_text
                and "正在拖拽" in preview_text
                and "正在拖拽" in ghost_text
                and i18n.t("cli.tui.dock.zone_bottom") in ghost_text
            )
            await pilot.mouse_up(None, offset=(target_x, target_y))
            await pilot.pause()
            under_nav_ok = (
                not preview.display
                and not ghost.display
                and not pane_mascot.has_class("-drag-source")
                and (mascot_header is None or not mascot_header.has_class("-dragging"))
                and pane_mascot.region.x == pane_nav.region.x
                and pane_mascot.region.y >= pane_nav.region.bottom
                and pane_content.region.width > 100
                and "shell" in store.load().layouts
            )

            # 拖拽角色框至主工作区底缘通栏停靠，验证“顶部 2 栏并排 + 底部独占整行”。
            rx = shell.region.x + shell.region.width // 2
            ry = shell.region.bottom - 1
            await _drag_pane(pilot, pane_mascot, rx, ry)
            root_preview_ok = (
                preview.display
                and preview.has_class("-root-zone")
                and ghost.display
                and i18n.t("cli.tui.dock.zone_root_bottom") in str(preview.render())
            )
            await pilot.mouse_up(None, offset=(rx, ry))
            await pilot.pause()
            full_row_ok = (
                root_preview_ok
                and not preview.display
                and not ghost.display
                and pane_mascot.region.width == shell.region.width
                and pane_nav.region.y == pane_content.region.y
                and pane_nav.region.x < pane_content.region.x
                and pane_mascot.region.y >= pane_nav.region.bottom
            )

            # 拖拽角色框至主内容区下方，验证角色分辨率随新内容框尺寸自适应更新。
            px_under_nav = dock.pixel_size
            cx = pane_content.region.x + pane_content.region.width // 2
            cy = pane_content.region.bottom - 2
            await _drag_pane(pilot, pane_mascot, cx, cy)
            await pilot.mouse_up(None, offset=(cx, cy))
            await pilot.pause()
            under_content_ok = (
                pane_mascot.region.y >= pane_content.region.bottom
                and pane_mascot.region.width == pane_content.region.width
                and dock.pixel_size >= 25
                and (dock.pixel_size != px_under_nav or pane_mascot.region.width > pane_nav.region.width)
            )
            saved_tree = shell.tree
            await pilot.press("q")

        # 重新启动应用后从同一偏好文件恢复自定义主工作区布局。
        restored_app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_provider=slots.load_mascot_slot(seed=7),
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(restored_app, size=(140, 38)) as pilot:
            await pilot.pause()
            restored_shell = restored_app.shell_workspace()
            if restored_shell is None:
                return False
            restored_ok = restored_shell.tree == saved_tree and restored_shell.is_custom_layout

            # 自定义停靠在主内容下方时，切换至数据库页仍保留角色内容框可见。
            await pilot.resize_terminal(120, 34)
            await pilot.pause()
            restored_app.show_page("database")
            await pilot.pause()
            custom_honored = restored_app.mascot_dock() is not None and restored_app.mascot_dock().display

            # 按 F8 键恢复默认布局并清空持久化记录，默认并排模式下数据库页在 120×34 尺寸下自动让出宽度。
            await pilot.press("f8")
            await pilot.pause()
            reset_ok = (
                not restored_shell.is_custom_layout
                and "shell" not in store.load().layouts
                and restored_app.mascot_dock() is not None
                and not restored_app.mascot_dock().display
            )
            await pilot.press("q")

    return (
        no_tooltips
        and default_width_ok
        and preview_ok
        and under_nav_ok
        and full_row_ok
        and under_content_ok
        and restored_ok
        and custom_honored
        and reset_ok
    )


async def _test_intra_page_dock_drag_resize_and_reset() -> bool:
    with TemporaryDirectory(prefix="akari-dock-pages-") as raw:
        store = TuiPrefsStore(Path(raw) / "tui.toml")
        app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="logs",
            boot_started_at=time.monotonic(),
            mascot_provider=None,
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(app, size=(130, 36)) as pilot:
            await pilot.pause()
            logs_page = app.page("logs")
            logs_ws = logs_page.query_one("#body", compat.DockWorkspace)
            p_proc = logs_ws.pane("processes")
            p_view = logs_ws.pane("viewer")
            if p_proc is None or p_view is None:
                return False

            # 拖拽日志页分隔条调整左右宽度并验证持久化。
            before_w = p_proc.region.width
            splitter = next((h for h in logs_ws.query(compat.DragHandle) if h.display), None)
            if splitter is None:
                return False
            sx = splitter.region.x
            sy = splitter.region.y + splitter.region.height // 2
            await pilot.mouse_down(None, offset=(sx, sy))
            await pilot.hover(None, offset=(sx + 10, sy))
            await pilot.mouse_up(None, offset=(sx + 10, sy))
            await pilot.pause()
            logs_resize_ok = p_proc.region.width > before_w and "page-logs" in store.load().layouts

            # 拖拽进程内容框标题栏至日志内容框中央交换位置。
            cx = p_view.region.x + p_view.region.width // 2
            cy = p_view.region.y + p_view.region.height // 2
            await _drag_pane(pilot, p_proc, cx, cy)
            await pilot.mouse_up(None, offset=(cx, cy))
            await pilot.pause()
            logs_swap_ok = p_proc.region.x > p_view.region.x

            # 按 F8 键恢复日志页默认布局。
            await pilot.press("f8")
            await pilot.pause()
            logs_reset_ok = (
                not logs_ws.is_custom_layout
                and p_proc.region.x < p_view.region.x
                and "page-logs" not in store.load().layouts
            )

            # 逐页校验全部多栏页面均挂载独立内容框工作区、支持重新排列且未设置悬浮提示。
            multi_pane_pages: tuple[tuple[str, str, tuple[str, ...]], ...] = (
                ("dashboard", "#dashboard-body", ("instances", "setup", "fields")),
                ("database", "#database-body", ("tables", "rows", "editor")),
                ("config", "#config-body", ("tables", "editor")),
                ("modules", "#body", ("list", "detail")),
                ("docs", "#body", ("list", "detail")),
                ("environment", "#environment-body", ("overview", "packages")),
                ("dev", "#dev-body", ("packages", "detail")),
                ("adapters", "#adapters-body", ("list", "detail")),
                ("doctor", "#doctor-body", ("list", "detail")),
            )
            pages_ok = True
            for page_key, ws_selector, pane_ids in multi_pane_pages:
                app.show_page(page_key)
                await pilot.pause()
                page = app.page(page_key)
                wait_idle = getattr(page, "wait_for_idle", None)
                if callable(wait_idle):
                    await wait_idle()
                    await pilot.pause()
                ws = page.query_one(ws_selector, compat.DockWorkspace)
                if any(widget.tooltip is not None for widget in ws.query("*")):
                    pages_ok = False
                    break
                if any(ws.pane(pid) is None for pid in pane_ids):
                    pages_ok = False
                    break
                if not ws.move_pane(pane_ids[0], pane_ids[-1], "center"):
                    pages_ok = False
                    break
                await pilot.pause()
                if not ws.is_custom_layout:
                    pages_ok = False
                    break
                ws.reset_layout(notify=True)
                await pilot.pause()

            # 校验开发页操作输出内容框按需显示并可参与布局重新排列。
            app.show_page("dev")
            await pilot.pause()
            dev_page = app.page("dev")
            dev_ws = dev_page.query_one("#dev-body", compat.DockWorkspace)
            output_pane = dev_ws.pane("output")
            output_hidden_initially = output_pane is not None and not output_pane.display
            dev_page.focus_output()
            await pilot.pause()
            output_shown = output_pane is not None and output_pane.display and output_pane.region.height >= 4

            # 校验数据库页可通过外缘通栏停靠组合为“首行 2 栏并排 + 次行独占整行”，再按 F8 键恢复默认布局。
            app.show_page("database")
            await pilot.pause()
            db_ws = app.page("database").query_one("#database-body", compat.DockWorkspace)
            p_tables = db_ws.pane("tables")
            p_rows = db_ws.pane("rows")
            p_editor = db_ws.pane("editor")
            db_mixed_ok = False
            if p_tables is not None and p_rows is not None and p_editor is not None:
                rx = db_ws.region.x + db_ws.region.width // 2
                ry = db_ws.region.bottom - 1
                await _drag_pane(pilot, p_editor, rx, ry)
                await pilot.mouse_up(None, offset=(rx, ry))
                await pilot.pause()
                db_mixed_ok = (
                    p_editor.region.width == db_ws.region.width
                    and p_tables.region.y == p_rows.region.y
                    and p_tables.region.x < p_rows.region.x
                    and p_editor.region.y >= p_tables.region.bottom
                )
                await pilot.press("f8")
                await pilot.pause()

            # 校验概览页在高度较小的横向内容框上拖放侧边分栏，组合为“首行独占整行 + 次行 2 栏并排”。
            app.show_page("dashboard")
            await pilot.pause()
            dash_page = app.page("dashboard")
            await dash_page.wait_for_idle()
            await pilot.pause()
            dash_ws = dash_page.query_one("#dashboard-body", compat.DockWorkspace)
            p_inst = dash_ws.pane("instances")
            p_setup = dash_ws.pane("setup")
            p_fields = dash_ws.pane("fields")
            dash_mixed_ok = False
            if p_inst is not None and p_setup is not None and p_fields is not None:
                sx = p_setup.region.right - 4
                sy = p_setup.region.y + p_setup.region.height // 2
                await _drag_pane(pilot, p_fields, sx, sy)
                await pilot.mouse_up(None, offset=(sx, sy))
                await pilot.pause()
                dash_mixed_ok = (
                    p_inst.region.width == dash_ws.region.width
                    and p_setup.region.y == p_fields.region.y
                    and p_setup.region.x < p_fields.region.x
                    and p_setup.region.y >= p_inst.region.bottom
                )
                await pilot.press("f8")
                await pilot.pause()

            # 校验数据库页在窄屏幕终端下切换至回退布局，扩大终端后恢复 3 栏布局。
            app.show_page("database")
            await pilot.pause()
            db_ws = app.page("database").query_one("#database-body", compat.DockWorkspace)
            await pilot.resize_terminal(60, 20)
            await pilot.pause()
            db_narrow_ok = db_ws.has_class("narrow") and db_ws.has_class("-compact")
            await pilot.resize_terminal(130, 36)
            await pilot.pause()
            db_wide_ok = not db_ws.has_class("narrow") and not db_ws.has_class("-compact")
            await pilot.press("q")

    return (
        logs_resize_ok
        and logs_swap_ok
        and logs_reset_ok
        and pages_ok
        and output_hidden_initially
        and output_shown
        and db_mixed_ok
        and dash_mixed_ok
        and db_narrow_ok
        and db_wide_ok
    )


async def _test_mascot_cross_workspace_mixed_partition_and_square_min() -> bool:
    with TemporaryDirectory(prefix="akari-dock-mixed-") as raw:
        store = TuiPrefsStore(Path(raw) / "tui.toml")
        app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="dashboard",
            boot_started_at=time.monotonic(),
            mascot_provider=slots.load_mascot_slot(seed=7),
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(app, size=(140, 38)) as pilot:
            await pilot.pause()
            await app.page("dashboard").wait_for_idle()
            await pilot.pause()
            shell = app.shell_workspace()
            dash_ws = app.page("dashboard").query_one("#dashboard-body", compat.DockWorkspace)
            if shell is None:
                return False
            p_mascot = shell.pane("mascot")
            p_fields = dash_ws.pane("fields")
            if p_mascot is None or p_fields is None:
                return False

            # 将角色框从外层主工作区直接拖入概览页“实例详情”右侧，组成混合分区。
            tx = p_fields.region.right - 5
            ty = p_fields.region.y + p_fields.region.height // 2
            await _drag_pane(pilot, p_mascot, tx, ty)
            dash_preview = dash_ws.query_one(compat.DockDropPreview)
            shell_ghost = shell.query_one(compat.DockDragGhost)
            cross_preview_ok = (
                dash_preview.display
                and shell_ghost.display
                and not app.screen.selections
                and i18n.t("cli.tui.dock.zone_right") in str(dash_preview.render())
                and "正在拖拽" in str(shell_ghost.render())
            )
            await pilot.mouse_up(None, offset=(tx, ty))
            await pilot.pause()
            await pilot.pause()

            p_inst = dash_ws.pane("instances")
            p_setup = dash_ws.pane("setup")
            p_m_dash = dash_ws.pane("mascot")
            dock = app.mascot_dock()
            if p_inst is None or p_setup is None or p_m_dash is None or dock is None:
                return False
            mixed_ok = (
                app.mascot_host_workspace() is dash_ws
                and not dash_preview.display
                and not shell_ghost.display
                and p_inst.region.width == dash_ws.region.width
                and p_setup.region.width == dash_ws.region.width
                and p_fields.region.y == p_m_dash.region.y
                and p_fields.region.x < p_m_dash.region.x
                and "page-dashboard" in store.load().layouts
            )

            # 拖拽页内水平分隔条将角色框缩小至最小正方形（27 列 × 14 行），校验 25×13 画布底行完整可见。
            x_splitter = next(
                (handle for handle in dash_ws.query(compat.DragHandle) if handle.display and handle.axis == "x"),
                None,
            )
            if x_splitter is None:
                return False
            sx = x_splitter.region.x
            sy = x_splitter.region.y + x_splitter.region.height // 2
            await pilot.mouse_down(None, offset=(sx, sy))
            await pilot.hover(None, offset=(sx + 25, sy))
            await pilot.mouse_up(None, offset=(sx + 25, sy))
            await pilot.pause()
            for _ in range(26):
                dock._provider.advance(250)
            dock._render_current()
            await pilot.pause()
            canvas = dock.query_one(compat.PixelCanvas)
            bottom_strip = canvas.render_line(int(canvas.content_size.height) - 1)
            square_min_ok = (
                p_m_dash.region.width == mascot.MIN_DOCK_WIDTH
                and p_m_dash.region.height == mascot.MIN_STAGE_HEIGHT
                and int(canvas.content_size.width) == 25
                and int(canvas.content_size.height) == 13
                and dock.pixel_size == 25
                and ("▄" in bottom_strip.text or "▀" in bottom_strip.text)
            )

            # 在页内停靠状态下按 Ctrl+B 键停用并重新启用，验证停用时相邻内容框自动占满、重新启用后角色框恢复原位。
            await pilot.press("ctrl+b")
            await pilot.pause()
            hidden_expand_ok = not dock.display and p_fields.region.width == dash_ws.region.width
            await pilot.press("ctrl+b")
            await pilot.pause()
            reopened_ok = dock.display and p_m_dash.display and p_fields.region.width < dash_ws.region.width

            # 页内模式下拖拽中途切换页面自动释放指针捕获，目标页面独立挂载自身角色框且外层角色框保持隐藏。
            p_m_drag = dash_ws.pane("mascot")
            mid_drag_release_ok = False
            if p_m_drag is not None and p_m_drag.header is not None:
                await _drag_pane(pilot, p_m_drag, 50, 20)
                app.show_page("logs")
                await pilot.pause()
                await pilot.pause()
                mid_drag_release_ok = (
                    app.mouse_captured is None
                    and not shell.query_one(compat.DockDragGhost).display
                    and len(app.query("#pane-mascot")) == 1
                )
            logs_ws = app.page("logs").query_one(compat.DockWorkspace)
            logs_dock = app.mascot_dock()
            shell_mascot = shell.pane("mascot")
            on_logs_page_ok = (
                app.mascot_placement == "page"
                and app.mascot_host_workspace() is logs_ws
                and logs_ws.pane("mascot") is not None
                and logs_dock is not None
                and logs_dock is not dock
                and logs_dock.display
                and (shell_mascot is None or not shell_mascot.display)
            )
            app.show_page("dashboard")
            app.show_page("logs")
            app.show_page("dashboard")
            await pilot.pause()
            await pilot.pause()
            back_to_dash_ok = (
                mid_drag_release_ok
                and len(app.query("#pane-mascot-dashboard")) == 1
                and app.mascot_host_workspace() is dash_ws
                and dash_ws.pane("mascot") is not None
                and app.mascot_dock() is dock
            )
            await pilot.press("q")

        # 重启应用后从持久化布局直接将角色框恢复至概览页内，并验证拖回侧边栏下方、拖离为独立浮层与吸附回停靠。
        restored = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="dashboard",
            boot_started_at=time.monotonic(),
            mascot_provider=slots.load_mascot_slot(seed=7),
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(restored, size=(140, 38)) as pilot:
            await pilot.pause()
            await restored.page("dashboard").wait_for_idle()
            await pilot.pause()
            r_shell = restored.shell_workspace()
            r_dash_ws = restored.page("dashboard").query_one("#dashboard-body", compat.DockWorkspace)
            if r_shell is None:
                return False
            r_mascot = r_dash_ws.pane("mascot")
            r_nav = r_shell.pane("nav")
            restored_in_page_ok = (
                restored.mascot_placement == "page"
                and restored.mascot_host_workspace() is r_dash_ws
                and r_mascot is not None
            )
            if r_mascot is None or r_nav is None:
                return False

            nx = r_nav.region.x + r_nav.region.width // 2
            ny = r_nav.region.bottom - 2
            await _drag_pane(pilot, r_mascot, nx, ny)
            return_preview_ok = (
                r_shell.query_one(compat.DockDropPreview).display and r_shell.query_one(compat.DockDragGhost).display
            )
            await pilot.mouse_up(None, offset=(nx, ny))
            await pilot.pause()
            await pilot.pause()
            r_shell_mascot = r_shell.pane("mascot")
            returned_to_shell_ok = (
                return_preview_ok
                and restored.mascot_placement == "shell"
                and restored.mascot_host_workspace() is r_shell
                and not r_dash_ws.has_pane_in_tree("mascot")
                and r_shell_mascot is not None
                and r_shell_mascot.display
                and r_shell_mascot.region.x == r_nav.region.x
                and r_shell_mascot.region.y > r_nav.region.y
            )

            # 从侧边栏下方拖入页面空白中心区域，验证脱离布局框架转为独立自由浮层。
            r_fields = r_dash_ws.pane("fields")
            if r_shell_mascot is None or r_fields is None:
                return False
            cx = r_fields.region.x + r_fields.region.width // 2
            cy = r_fields.region.y + r_fields.region.height // 2
            await _drag_pane(pilot, r_shell_mascot, cx, cy)
            detach_ghost_ok = r_shell.query_one(compat.DockDragGhost).display
            await pilot.mouse_up(None, offset=(cx, cy))
            await pilot.pause()
            r_overlay = restored.floating_mascot_overlay()
            detached_float_ok = (
                detach_ghost_ok
                and restored.mascot_placement == "floating"
                and restored.mascot_host_workspace() is None
                and r_overlay is not None
                and r_overlay.display
                and not r_shell_mascot.display
            )

            # 将独立自由浮层拖回侧边栏下方，验证吸附预览生效并重新停靠回外层主工作区。
            snap_back_ok = False
            if r_overlay is not None:
                fx = r_overlay.region.x + 6
                fy = r_overlay.region.y + 1
                nav_x = r_nav.region.x + r_nav.region.width // 2
                nav_y = r_nav.region.bottom - 2
                await pilot.mouse_down(None, offset=(fx, fy))
                await pilot.hover(None, offset=(nav_x, nav_y))
                await pilot.pause()
                float_preview_ok = r_shell.query_one(compat.DockDropPreview).display
                await pilot.mouse_up(None, offset=(nav_x, nav_y))
                await pilot.pause()
                snap_back_ok = (
                    float_preview_ok
                    and restored.mascot_placement == "shell"
                    and not r_overlay.display
                    and r_shell_mascot.display
                    and r_shell_mascot.region.x == r_nav.region.x
                    and r_shell_mascot.region.y > r_nav.region.y
                )
            await pilot.press("q")

        # 品牌包卸载后，加载包含角色节点的页内持久化布局与浮层偏好时自动移除该节点。
        saved_dash = layout_tree.insert_pane(
            r_dash_ws.default_tree,
            "mascot",
            "fields",
            "right",
            ratio=0.72,
        )
        store.update_layout("page-dashboard", layout_tree.serialize_tree(saved_dash))
        store.update_mascot(placement="floating", float_x=24, float_y=6, float_width=32, float_height=16)
        no_brand = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="dashboard",
            boot_started_at=time.monotonic(),
            mascot_provider=None,
            prefs_store=store,
            persist_prefs=False,
        )
        async with compat.app_test(no_brand, size=(140, 38)) as pilot:
            await pilot.pause()
            await no_brand.page("dashboard").wait_for_idle()
            await pilot.pause()
            nb_dash_ws = no_brand.page("dashboard").query_one("#dashboard-body", compat.DockWorkspace)
            decoupled_ok = (
                not nb_dash_ws.has_pane_in_tree("mascot")
                and no_brand.mascot_dock() is None
                and no_brand.floating_mascot_overlay() is None
            )
            await pilot.press("q")

    return (
        cross_preview_ok
        and mixed_ok
        and square_min_ok
        and hidden_expand_ok
        and reopened_ok
        and on_logs_page_ok
        and back_to_dash_ok
        and restored_in_page_ok
        and returned_to_shell_ok
        and detached_float_ok
        and snap_back_ok
        and decoupled_ok
    )


@func_case
async def test_tui_dock_layout(tester: Tester):
    """cli.tui.layout_tree 平铺内容框拖拽停靠、缩放与布局持久化测试"""
    _use_cli_locale()
    await tester.test(_test_layout_tree_geometry_and_pruning, "布局树几何计算、约束裁剪与隐藏节点折叠正确")
    await tester.test(_test_layout_tree_move_resize_and_reset, "布局树交换位置、4 向分栏、比例缩放与重置生效")
    await tester.test(_test_layout_tree_drop_zones_and_serialization, "停靠分区判定、预览矩形与布局序列化往返读写一致")
    await tester.test(
        _test_shell_drag_redock_adaptive_mascot_and_persistence,
        "主工作区拖拽停靠、角色自适应分辨率、自定义位置保留与布局持久化生效",
    )
    await tester.test(
        _test_intra_page_dock_drag_resize_and_reset,
        "各多栏页面内容框拖拽交换位置、缩放、F8 重置与窄屏幕终端自适应生效",
    )
    await tester.test(
        _test_mascot_cross_workspace_mixed_partition_and_square_min,
        "角色内容框跨工作区混合分区、最小正方形裁剪、切换页面恢复与无品牌包回退生效",
    )
    return tester
