"""日志页的文件计数、底部跟随与关键词筛选测试。"""

import time
from pathlib import Path
from tempfile import TemporaryDirectory

from akaribot.cli import i18n
from akaribot.cli.tui import _compat as compat
from akaribot.cli.tui import context
from akaribot.cli.tui.app import TuiApp
from akaribot.cli.tui.logs import FileLogSource, LogsPage, StaticLogSource
from akaribot.testing import Tester, func_case

FILES = {
    "BotDaemon_2026-09-24.log": ["a1", "a2"],
    "BotDaemon_2026-09-25.log": ["b1"],
    "BotDaemon_debug_2026-09-25.log": ["d1"],
    "Server_2026-09-25.log": ["s1", "s2", "s3"],
    "Server_debug_2026-09-25.log": ["s4"],
}

LONG_FILE = "BotDaemon_2026-09-25.log"
LONG_LINES = {LONG_FILE: [f"line {index:03d}" for index in range(60)]}

FILTER_LINES = {LONG_FILE: ["boot ok", "ERROR disk full", "warn low memory", "error retry", "boot done"]}


def _use_cli_locale() -> None:
    i18n.build_locale_snapshot(list(i18n.SUPPORTED_LOCALES), [i18n.locales_dir()], "akaribot-cli")
    i18n.connect_locale_snapshot("akaribot-cli")


def _source(**kwargs) -> StaticLogSource:
    params = {"files": FILES}
    params.update(kwargs)
    return StaticLogSource(**params)


async def _with_page(body, source=None, size=(110, 32)):
    chosen = source if source is not None else _source()
    app = TuiApp(
        sources={"logs": chosen},
        initial_page="logs",
        boot_started_at=time.monotonic(),
        mascot_provider=None,
    )
    async with compat.app_test(app, size=size) as pilot:
        page = app.page("logs")
        await pilot.pause()
        return await body(app, page, pilot, chosen)


def _labels(page) -> tuple[str, ...]:
    return page.process_labels()


async def _test_counts_are_file_counts():
    # 进程计数为日志文件数，“全部进程”显示文件总数。
    async def body(app, page, pilot, source):
        labels = _labels(page)
        await pilot.press("q")
        return labels

    labels = await _with_page(body)
    return (
        i18n.t("cli.tui.logs.process_item", name=i18n.t("cli.tui.logs.all_processes"), count=5) in labels
        and i18n.t("cli.tui.logs.process_item", name="BotDaemon", count=3) in labels
        and i18n.t("cli.tui.logs.process_item", name="Server", count=2) in labels
    )


async def _test_switched_process_stays_highlighted():
    # ListView 仅在 index 变化时更新高亮，重建列表后选中行必须保持高亮。
    # 切换进程会通过 clear() 与 extend() 重建条目，且重建前后 index 保持不变。
    async def body(app, page, pilot, source):
        list_view = page.query_one("#process-list", compat.ListView)
        states = [bool(item.highlighted) for item in list_view.children]
        target = len(list_view.children) - 1
        row = list_view.children[target].region
        await pilot.click("#process-list", offset=(6, row.y - list_view.region.y))
        await pilot.pause()
        after_click = (list_view.index, [bool(item.highlighted) for item in list_view.children])
        page.refresh_files()
        await pilot.pause()
        after_rescan = (list_view.index, [bool(item.highlighted) for item in list_view.children])
        await pilot.press("q")
        return target, states, after_click, after_rescan

    target, states, after_click, after_rescan = await _with_page(body)

    def only(index, flags):
        return flags[index] is True and sum(flags) == 1

    return (
        only(0, states) and after_click[0] == target and only(target, after_click[1]) and only(target, after_rescan[1])
    )


async def _test_counts_survive_process_filter():
    # 切换进程过滤后，各进程的日志计数仍按全部文件统计，保持恒定。
    async def body(app, page, pilot, source):
        before = _labels(page)
        for process in ("BotDaemon", "Server", None):
            page.select_process(process)
            await pilot.pause()
            if _labels(page) != before:
                await pilot.press("q")
                return before, _labels(page)
        await pilot.press("q")
        return before, before

    before, after = await _with_page(body)
    return before == after and len(before) == 3


async def _test_filter_keeps_following_in_that_process():
    # 过滤仅限定可见文件与跟随目标，各进程计数保持不变。
    async def body(app, page, pilot, source):
        page.select_process("Server")
        await pilot.pause()
        followed = page.followed_file
        await pilot.press("q")
        return followed.name, followed.process, len(page.files)

    name, process, visible = await _with_page(body)
    return process == "Server" and name.startswith("Server") and visible == 2


async def _test_rescan_picks_up_new_file():
    # 重新枚举目录后，文件计数应包含新增日志。
    async def body(app, page, pilot, source):
        before = _labels(page)
        source.append("Server_2026-09-26.log", "s5")
        page.action_rescan()
        await pilot.pause()
        after = _labels(page)
        await pilot.press("q")
        return before, after

    before, after = await _with_page(body)
    return (
        i18n.t("cli.tui.logs.process_item", name="Server", count=2) in before
        and i18n.t("cli.tui.logs.process_item", name="Server", count=3) in after
        and i18n.t("cli.tui.logs.process_item", name=i18n.t("cli.tui.logs.all_processes"), count=6) in after
    )


async def _test_scroll_back_is_not_yanked_to_end():
    # 向上滚动暂停跟随，恢复跟随后滚动到底部。
    async def body(app, page, pilot, source):
        pane = page.query_one("#log-pane", compat.VerticalScroll)
        await pilot.pause()
        pinned = pane.is_vertical_scroll_end
        pane.scroll_home(animate=False)
        await pilot.pause()
        detached = not pane.is_vertical_scroll_end
        source.append(LONG_FILE, "line 060")
        page.follow_once()
        await pilot.pause()
        kept = pane.scroll_offset.y == 0 and page.visible_text.endswith("line 060")
        page._tick()
        await pilot.pause()
        paused = page.paused
        hint = i18n.t("cli.tui.logs.status_resume_hint") in page.status_text
        page.toggle_pause()
        await pilot.pause()
        back = pane.is_vertical_scroll_end
        await pilot.press("q")
        return pinned, detached, kept, paused, hint, back

    pinned, detached, kept, paused, hint, back = await _with_page(body, source=_source(files=LONG_LINES))
    return pinned and detached and kept and paused and hint and back


async def _test_keyword_filter_limits_display_only():
    # 筛选仅限定显示内容，缓冲、读取偏移量与跟随状态保持不变。清空后恢复全文。
    async def body(app, page, pilot, source):
        await pilot.press("slash")
        await pilot.pause()
        focused = page.query_one("#filter", compat.Input).has_focus
        before_offset = page.read_offset
        before_lines = page.buffer_lines
        page.set_filter("error")
        await pilot.pause()
        shown = page.visible_text
        hits = page.filter_hits
        offset_kept = page.read_offset == before_offset
        buffer_kept = page.buffer_lines == before_lines
        counted = i18n.t("cli.tui.logs.status_filter", keyword="error", hits=2) in page.status_text
        source.append(LONG_FILE, "error again")
        page.follow_once()
        await pilot.pause()
        followed = page.visible_text.endswith("error again") and page.read_offset > before_offset
        await pilot.press("escape")
        await pilot.pause()
        cleared = page.filter_keyword == "" and len(page.visible_text.split("\n")) == len(page.buffer_lines)
        await pilot.press("q")
        return focused, shown, hits, offset_kept, buffer_kept, counted, followed, cleared

    focused, shown, hits, offset_kept, buffer_kept, counted, followed, cleared = await _with_page(
        body, source=_source(files=FILTER_LINES)
    )
    return (
        focused
        and shown == "ERROR disk full\nerror retry"
        and hits == 2
        and offset_kept
        and buffer_kept
        and counted
        and followed
        and cleared
    )


async def _test_debug_menu_switches_preference():
    # 按 m 键打开日志级别菜单，仅列出当前以外的级别选项。选择后生效，取消则不修改。
    async def body(app, page, pilot, source):
        page.focus_primary()
        await pilot.pause()
        await pilot.press("m")
        await pilot.pause()
        offered = [
            str(button.label) for button in app.screen.query("#choice-actions Button") if button.id != "choice-cancel"
        ]
        app.screen.query_one("#choice-1", compat.Button).press()
        await pilot.pause()
        chosen = page.debug_preference
        await pilot.press("m")
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        kept = page.debug_preference
        await pilot.press("q")
        return offered, chosen, kept

    offered, chosen, kept = await _with_page(body)
    return (
        offered == [i18n.t("cli.tui.logs.debug_info"), i18n.t("cli.tui.logs.debug_debug")]
        and chosen == "debug"
        and kept == "debug"
    )


async def _test_low_frequency_bindings_stay_out_of_footer():
    hidden = {binding.key for binding in LogsPage.BINDINGS if not binding.show}
    shown = {binding.key for binding in LogsPage.BINDINGS if binding.show}
    return {"m", "r", "escape"} <= hidden and {"space", "c", "slash"} <= shown and "d" not in hidden | shown


async def _test_action_buttons_fit_after_resize_and_label_changes():
    async def body(app, page, pilot, source):
        results = []
        for width, height in ((80, 24), (60, 20), (50, 24), (120, 40)):
            await pilot.resize_terminal(width, height)
            for _ in range(3):
                page.toggle_pause()
                await pilot.pause()
                actions = page.query_one("#actions", compat.ButtonFlow)
                status = page.query_one("#status", compat.Static)
                content = page.query_one("#body")
                results.append(
                    content.content_region.height >= 5
                    and content.region.bottom <= actions.region.y
                    and actions.region.bottom <= status.region.y
                    and status.region.bottom <= page.region.bottom
                    and all(
                        button.region.width > 0
                        and button.region.x >= actions.content_region.x
                        and button.region.right <= actions.content_region.right
                        and button.region.y >= actions.region.y
                        and button.region.bottom <= actions.region.bottom
                        for button in actions.query(compat.Button)
                    )
                )
        return all(results)

    return await _with_page(body)


def _test_file_source_explicit_root_overrides_active():
    with TemporaryDirectory(prefix="akari-log-root-") as raw:
        explicit = (Path(raw) / "explicit").resolve()
        active = (Path(raw) / "active").resolve()
        explicit.mkdir()
        active.mkdir()
        previous = context.active_root()
        context.set_active_root(active)
        try:
            explicit_path = FileLogSource(root=explicit).logs_path()
            active_path = FileLogSource().logs_path()
        finally:
            context.set_active_root(previous)
    return explicit_path == explicit / "logs" and active_path == active / "logs"


@func_case
async def test_tui_logs(tester: Tester):
    """cli.tui.logs 进程计数、底部跟随与关键词过滤测试"""
    _use_cli_locale()
    await tester.test(_test_counts_are_file_counts, "计数是各进程的日志文件数")
    await tester.test(_test_switched_process_stays_highlighted, "切换日志后选中行仍然高亮")
    await tester.test(_test_counts_survive_process_filter, "切换过滤后计数不变")
    await tester.test(_test_filter_keeps_following_in_that_process, "进程过滤仅影响可见文件与跟随目标")
    await tester.test(_test_rescan_picks_up_new_file, "重新枚举后计数随目录更新")
    await tester.test(_test_scroll_back_is_not_yanked_to_end, "向上滚动后暂停底部跟随并保持当前位置")
    await tester.test(_test_keyword_filter_limits_display_only, "关键词过滤仅更新显示并统计匹配行数")
    await tester.test(_test_debug_menu_switches_preference, "日志级别菜单切换 debug 偏好，取消时保持不变")
    await tester.test(_test_low_frequency_bindings_stay_out_of_footer, "低频快捷键未显示在页脚中")
    await tester.test(_test_action_buttons_fit_after_resize_and_label_changes, "缩放与切换日志状态后全部按钮可见")
    await tester.test(_test_file_source_explicit_root_overrides_active, "明确指定的实例根目录优先于界面当前实例")
    return tester
