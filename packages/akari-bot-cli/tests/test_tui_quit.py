import asyncio
import io
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from akaribot.cli import i18n
from akaribot.cli.tui import _compat as compat
from akaribot.cli.tui import selfcheck
from akaribot.cli.tui.app import TuiApp, run_tui_app
from akaribot.cli.tui.config import ConfigField, StaticConfigSource
from akaribot.cli.tui.database import ColumnInfo, StaticDatabaseSource, TableInfo
from akaribot.cli.tui.modules import ModuleRecord, StaticModuleSource
from akaribot.cli.tui_prefs import TuiPrefsStore
from akaribot.testing import Tester, func_case


async def _test_dirty_quit_keeps_or_discards():
    for key in ("q", "ctrl+q"):
        source = StaticConfigSource(("config",), {"config": (ConfigField("name", value="before"),)})
        app = TuiApp(sources={"config": source}, initial_page="config", mascot_provider=None)
        async with compat.app_test(app, size=(80, 24)) as pilot:
            await pilot.pause()
            await app.page("config").wait_for_idle()
            await pilot.pause()
            page = app.page("config")
            page.row_for("name").set_text("edited")
            page.focus_primary()
            await pilot.press(key)
            await pilot.pause()
            if len(app.screen_stack) != 2 or page.dirty_note() not in app.screen.choice_hint:
                return False
            await pilot.press(key)
            await pilot.pause()
            if len(app.screen_stack) != 2:
                return False
            await pilot.click("#choice-cancel")
            await pilot.pause()
            if not app.is_running or page.row_for("name").text != "edited":
                return False
            await pilot.press(key)
            await pilot.pause()
            await pilot.click("#choice-0")
            await pilot.pause()
            if not app._exit:
                return False
    return True


async def _test_hidden_dirty_database_and_busy_quit():
    source = StaticDatabaseSource(
        (TableInfo("items", columns=(ColumnInfo("id", pk=True), ColumnInfo("value"))),),
        {"items": ({"id": "one", "value": "before"},)},
    )
    app = TuiApp(sources={"database": source}, initial_page="database", mascot_provider=None)
    async with compat.app_test(app, size=(80, 24)) as pilot:
        await pilot.pause()
        await app.page("database").wait_for_idle()
        await pilot.pause()
        page = app.page("database")
        page.set_editor_value("value", "edited")
        app.show_page("misc")
        app.run_worker(asyncio.sleep(30), group="test-background")
        await pilot.pause()
        await pilot.press("ctrl+q")
        await pilot.pause()
        hint = app.screen.choice_hint
        if not page.dirty_note() or page.dirty_note() not in hint or "test-background" not in hint:
            return False
        await pilot.press("escape")
        await pilot.pause()
        return app.is_running and page.editor_values()["value"] == "edited" and source.writes == []


async def _test_clean_quit_has_no_dialog():
    app = TuiApp(initial_page="misc", mascot_provider=None)
    async with compat.app_test(app, size=(80, 24)) as pilot:
        await pilot.pause()
        await pilot.press("ctrl+q")
        return app._exit and len(app.screen_stack) == 1


async def _test_cancel_quit_restores_edit_focus():
    source = StaticConfigSource(("config",), {"config": (ConfigField("name", value="before"),)})
    app = TuiApp(sources={"config": source}, initial_page="config", mascot_provider=None)
    async with compat.app_test(app, size=(80, 24)) as pilot:
        await pilot.pause()
        page = app.page("config")
        await page.wait_for_idle()
        await pilot.pause()
        row = page.row_for("name")
        row.set_text("edited")
        editor = row.query_one(compat.Input)
        editor.focus()
        await pilot.pause()
        await pilot.press("ctrl+q")
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        return app.focused is editor and row.text == "edited" and app.is_running


def _run_fatal_crash_cases() -> bool:
    record = ModuleRecord(name="dice", dist="akari-bot-module-dice", version="1.0.0", state="installed")

    class _BoomApp(TuiApp):
        def on_mount(self) -> None:
            super().on_mount()
            self.set_timer(0.05, self._trigger_error)

        def _trigger_error(self) -> None:
            raise ValueError("fatal drag traceback probe")

        def _fatal_error(self) -> None:
            # 模拟 Rich 展开局部变量失败，验证纯文本 traceback 回退仍生效。
            raise RuntimeError("rich render broken")

    with TemporaryDirectory(prefix="akari-tui-crash-") as raw:
        crash_log = Path(raw) / "tui-crash.log"
        prefs = TuiPrefsStore(Path(raw) / "tui.toml")
        buf = io.StringIO()
        prev_stderr = sys.stderr
        sys.stderr = buf
        try:
            app = _BoomApp(
                source=StaticModuleSource([record], available=[record]),
                sources=selfcheck.self_check_sources(),
                initial_page="dashboard",
                boot_started_at=time.monotonic(),
                mascot_provider=None,
                prefs_store=prefs,
                persist_prefs=False,
            )
            result = run_tui_app(app, mouse=False, headless=True, crash_log=crash_log)
        finally:
            sys.stderr = prev_stderr
        stderr_out = buf.getvalue()
        log_text = crash_log.read_text(encoding="utf-8") if crash_log.is_file() else ""
        return (
            result.exit_code == 1
            and result.crash_log == crash_log
            and "Traceback (most recent call last):" in result.error_traceback
            and "ValueError: fatal drag traceback probe" in result.error_traceback
            and "Traceback (most recent call last):" in stderr_out
            and "ValueError: fatal drag traceback probe" in stderr_out
            and "page: dashboard" in log_text
            and "ValueError: fatal drag traceback probe" in log_text
        )


async def _test_fatal_exception_emits_traceback_and_crash_log() -> bool:
    return await asyncio.to_thread(_run_fatal_crash_cases)


@func_case
async def test_tui_quit(tester: Tester):
    i18n.build_locale_snapshot(list(i18n.SUPPORTED_LOCALES), [i18n.locales_dir()], "akaribot-cli")
    i18n.connect_locale_snapshot("akaribot-cli")
    await tester.test(_test_dirty_quit_keeps_or_discards, "退出确认保护配置编辑且连续触发仅保留单层确认框")
    await tester.test(_test_hidden_dirty_database_and_busy_quit, "退出时同时提示隐藏页面数据库编辑和后台任务")
    await tester.test(_test_clean_quit_has_no_dialog, "无未保存内容和任务时直接退出")
    await tester.test(_test_cancel_quit_restores_edit_focus, "取消退出恢复字段输入焦点")
    await tester.test(
        _test_fatal_exception_emits_traceback_and_crash_log,
        "致命异常退出返回非零退出码、输出完整 traceback 并写入崩溃日志",
    )
    return tester
