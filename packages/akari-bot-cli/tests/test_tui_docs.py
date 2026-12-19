"""文档页列表与详情、搜索、多选、构建、预览与部署测试。

数据源使用静态模拟对象，预览服务在进程内运行。浏览器调用按传入参数检查。
"""

import asyncio
import json
import time
from collections.abc import Sequence
from pathlib import Path
from unittest import mock

from akaribot.cli import i18n
from akaribot.cli.tui import _compat as compat
from akaribot.cli.tui.app import PAGE_BLURB, PAGES, TuiApp
from akaribot.cli.tui.docs import (
    DocsPackageRow,
    DocsPageRow,
    DocsView,
    StaticDocsSource,
    SubprocessDocsSource,
    ToolchainInfo,
)
from akaribot.cli.tui.modules import OperationResult
from akaribot.testing import Tester, func_case

PREVIEW_URL = "http://127.0.0.1:43117/"
BUILD_AT = "2026-10-01T12:00:00Z"


def _use_cli_locale() -> None:
    i18n.build_locale_snapshot(list(i18n.SUPPORTED_LOCALES), [i18n.locales_dir()], "akaribot-cli")
    i18n.connect_locale_snapshot("akaribot-cli")


def _pages() -> tuple[DocsPackageRow, ...]:
    return (
        DocsPackageRow(
            key="core",
            group="cli",
            dist="akari-bot-core",
            version="0.1.0",
            title="核心",
            summary="运行时与公共设施",
            pages=(
                DocsPageRow(path="index.md", title="概览", order=0, description="入口"),
                DocsPageRow(path="api.md", title="API", order=10),
            ),
            doc_path="/tmp/docss/core",
            editable=True,
            category="核心文档",
        ),
        DocsPackageRow(
            key="dice",
            group="module",
            dist="akari-bot-module-dice",
            version="0.2.0",
            title="骰子",
            summary="骰子模块",
            pages=(DocsPageRow(path="index.md", title="概览"),),
            doc_path="/tmp/docss/dice",
        ),
    )


def _view(*, ready: bool = True, build: dict | None = None) -> DocsView:
    return DocsView(
        packages=_pages(),
        toolchain=ToolchainInfo(
            node="/usr/bin/node",
            npm="/usr/bin/npm",
            node_version="v20.11.0",
            npm_version="10.2.4",
            ready=ready,
            detail="" if ready else "未找到 npm",
        ),
        config={"path": "/tmp/inst/docs.toml", "out_dir": "/tmp/inst/cache/docs/site"},
        build=build,
        deploys=({"at": "2026-10-02T08:00:00Z", "target": "vercel:demo", "status": "ok"},),
        warnings=("跳过 akari-bot-module-dice：缺少 index.md",),
    )


BUILT = {"generated_at": BUILD_AT, "packages": ["core"], "fingerprint": "abcdef123456"}


async def _wait_until(predicate, timeout: float = 1.5) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        await asyncio.sleep(0.01)
    return False


async def _more(app, pilot, index: int) -> None:
    # 部署、同步主题、安装依赖与任务日志均收纳于快捷键 m 菜单中，按菜单顺序选择。
    await pilot.press("m")
    await pilot.pause()
    app.screen.query_one(f"#choice-{index}", compat.Button).press()
    await pilot.pause()


async def _with_page(body, source=None, *, size=(120, 34)):
    chosen = source or StaticDocsSource(_view(build=BUILT), url=PREVIEW_URL)
    app = TuiApp(
        sources={"docs": chosen},
        initial_page="docs",
        boot_started_at=time.monotonic(),
        mascot_provider=None,
    )
    async with compat.app_test(app, size=size) as pilot:
        page = app.page("docs")
        await page.wait_for_idle()
        await pilot.pause()
        return await body(app, page, pilot, chosen)


async def _test_page_registered_in_navigation():
    async def body(app, page, pilot, source):
        nav = app.query_one("#nav", compat.ListView)
        ids = [child.id for child in nav.children]
        await pilot.press("q")
        return app.active_page, "nav-docs" in ids

    active, listed = await _with_page(body)
    return (
        any(key == "docs" for key, _, _ in PAGES)
        and PAGE_BLURB.get("docs") == "cli.tui.nav.blurb.docs"
        and active == "docs"
        and listed
    )


async def _test_list_and_detail_show_package_fields():
    async def body(app, page, pilot, source):
        rows = page.row_texts()
        columns = page.column_text()
        detail = page.detail_text
        status = page.status_text
        await pilot.press("q")
        return rows, columns, detail, status

    rows, columns, detail, status = await _with_page(body)
    return (
        len(rows) == 2
        and "core" in rows[0]
        and "核心" in rows[0]
        and "0.1.0" in rows[0]
        and "cli" in rows[0]
        and i18n.t("cli.tui.docs.column_key") in columns
        and i18n.t("cli.tui.docs.field_dist") in detail
        and "akari-bot-core" in detail
        and "/tmp/docss/core" in detail
        and i18n.t("cli.tui.docs.version") in detail
        and "v20.11.0" in detail
        and i18n.t("cli.tui.docs.category") in detail
        and "核心文档" in detail
        and "API" in detail
        and i18n.t("cli.tui.docs.status_loaded", count=2) == status
    )


async def _test_search_filters_and_escape_clears():
    async def body(app, page, pilot, source):
        page.set_query("dice")
        await pilot.pause()
        filtered = page.visible_packages
        rows = page.row_texts()
        page.query_one("#docs-list", compat.ListView).focus()
        await pilot.press("escape")
        await pilot.pause()
        cleared = page.visible_packages
        query = page.search_query
        await pilot.press("q")
        return filtered, rows, cleared, query

    filtered, rows, cleared, query = await _with_page(body)
    return (
        [package.key for package in filtered] == ["dice"]
        and len(rows) == 1
        and "dice" in rows[0]
        and [package.key for package in cleared] == ["core", "dice"]
        and query == ""
    )


async def _test_space_select_all_and_clear():
    async def body(app, page, pilot, source):
        await pilot.press("space")
        await pilot.pause()
        one = page.selected_keys
        await pilot.press("a")
        await pilot.pause()
        every = page.selected_keys
        marked_rows = [row for row in page.row_texts() if row.startswith("✓")]
        await pilot.press("c")
        await pilot.pause()
        none = page.selected_keys
        await pilot.press("q")
        return one, every, len(marked_rows), none

    one, every, marked, none = await _with_page(body)
    return one == ("core",) and every == ("core", "dice") and marked == 2 and none == ()


class _Stream:
    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = chunks

    async def read(self) -> bytes:
        return b"".join(self._chunks)

    def __aiter__(self):
        self._iterator = iter(self._chunks)
        return self

    async def __anext__(self) -> bytes:
        try:
            return next(self._iterator)
        except StopIteration:
            raise StopAsyncIteration from None


class _BuildProcess:
    def __init__(self, payload: dict) -> None:
        self.stdout = _Stream([json.dumps(payload).encode()])
        self.stderr = _Stream([])
        self.returncode = None

    async def wait(self) -> int:
        self.returncode = 0
        return 0


async def _test_build_reuses_cached_output():
    process = _BuildProcess({"reused": True, "packages": ["core"], "duration_ms": 5, "log": "cached\n"})
    source = SubprocessDocsSource(root=Path("/tmp"))
    lines: list[str] = []
    with mock.patch(
        "akaribot.cli.tui.docs.asyncio.create_subprocess_exec",
        new=mock.AsyncMock(return_value=process),
    ):
        result = await source.build((), lines.append)
    return result.ok and result.message == i18n.t("cli.tui.docs.build_reused", count=1, duration=5) and lines == []


async def _test_build_passes_selected_keys_or_none():
    async def body(app, page, pilot, source):
        await pilot.press("space")
        await pilot.pause()
        await pilot.press("b")
        await page.wait_for_idle()
        await pilot.pause()
        first = list(source.build_keys)
        selected_status = page.status_text
        await pilot.press("c")
        await pilot.pause()
        await pilot.press("b")
        await page.wait_for_idle()
        await pilot.pause()
        await pilot.press("q")
        return first, source.build_keys, selected_status, page.status_text

    first, calls, selected_status, all_status = await _with_page(body)
    return (
        first == [("core",)]
        and calls == [("core",), ()]
        and i18n.t("cli.tui.docs.build_done", count=1, duration=0) == selected_status
        and i18n.t("cli.tui.docs.build_done", count=2, duration=0) == all_status
    )


async def _test_build_streams_logs_into_panel():
    source = StaticDocsSource(
        _view(build=BUILT),
        build_result=OperationResult(True, i18n.t("cli.tui.docs.build_done", count=2, duration=42), "built"),
        stream_lines=("正在准备 Node 工具链…", "npm install output", "✓ built in 512ms"),
    )

    async def body(app, page, pilot, chosen):
        pane = page.query_one("#log-pane", compat.VerticalScroll)
        before = pane.display
        await pilot.press("b")
        await page.wait_for_idle()
        await pilot.pause()
        text = page.log_text
        visible = pane.display
        await _more(app, pilot, 3)
        hidden = pane.display
        await _more(app, pilot, 3)
        shown = pane.display
        await pilot.press("q")
        return before, text, visible, hidden, shown

    before, text, visible, hidden, shown = await _with_page(body, source, size=(80, 24))
    return not before and all(line in text for line in source.stream_lines) and visible and not hidden and shown


async def _test_theme_sync_and_dependency_actions():
    source = StaticDocsSource(
        _view(build=BUILT),
        sync_result=OperationResult(
            True,
            i18n.t("cli.tui.docs.theme_synced", before="a" * 12, after="b" * 12),
            "git-sync",
        ),
        install_result=OperationResult(
            True,
            i18n.t("cli.tui.docs.deps_ready", version="2.0.0"),
            "npm-install",
        ),
    )

    async def body(app, page, pilot, chosen):
        ids = ("build", "serve", "open", "more", "refresh")
        buttons = [page.query_one(f"#{button_id}", compat.Button) for button_id in ids]
        visible = all(page.region.contains_region(button.region) for button in buttons)
        await _more(app, pilot, 1)
        await page.wait_for_idle()
        await pilot.pause()
        synced = (page.status_text, page.log_text, chosen.calls["sync_theme"])
        await _more(app, pilot, 2)
        await page.wait_for_idle()
        await pilot.pause()
        installed = (page.status_text, page.log_text, chosen.calls["install_deps"])
        await pilot.press("q")
        return visible, synced, installed

    visible, synced, installed = await _with_page(body, source, size=(80, 24))
    return (
        visible
        and synced
        == (
            i18n.t("cli.tui.docs.theme_synced", before="a" * 12, after="b" * 12),
            "git-sync",
            1,
        )
        and installed
        == (
            i18n.t("cli.tui.docs.deps_ready", version="2.0.0"),
            "npm-install",
            1,
        )
    )


async def _test_subprocess_theme_sync_and_dependency_messages():
    source = SubprocessDocsSource(root=Path("/tmp"))
    sync_process = _BuildProcess(
        {
            "ok": True,
            "before": "a" * 40,
            "after": "b" * 40,
            "changed": True,
            "log": "synced\n",
        }
    )
    install_process = _BuildProcess({"ok": True, "vitepress": "2.0.0", "path": "/tmp/cache/docs"})
    with mock.patch(
        "akaribot.cli.tui.docs.asyncio.create_subprocess_exec",
        new=mock.AsyncMock(side_effect=[sync_process, install_process]),
    ):
        synced = await source.sync_theme()
        installed = await source.install_dependencies()
    return (
        synced.ok
        and synced.message == i18n.t("cli.tui.docs.theme_synced", before="a" * 12, after="b" * 12)
        and installed.ok
        and installed.message == i18n.t("cli.tui.docs.deps_ready", version="2.0.0")
    )


async def _test_preview_start_stop_and_open():
    async def body(app, page, pilot, source):
        await pilot.press("p")
        await page.wait_for_idle()
        await pilot.pause()
        running = page.server_running
        status = page.status_text
        url = page.preview_url
        with mock.patch("akaribot.cli.tui.docs.webbrowser.open", return_value=True) as opener:
            await pilot.press("o")
            await pilot.pause()
            opened = list(opener.call_args_list)
        await pilot.press("p")
        await page.wait_for_idle()
        await pilot.pause()
        stopped = page.server_running
        await pilot.press("q")
        return running, status, url, opened, stopped, source.calls

    running, status, url, opened, stopped, calls = await _with_page(body)
    return (
        running
        and status == i18n.t("cli.tui.docs.serve_ready", url=PREVIEW_URL)
        and url == PREVIEW_URL
        and [call.args for call in opened] == [(PREVIEW_URL,)]
        and not stopped
        and calls["serve"] == 1
        and calls["stop"] == 1
    )


async def _test_preview_requires_build_first():
    source = StaticDocsSource(_view(build=None), url=PREVIEW_URL)

    async def body(app, page, pilot, chosen):
        await pilot.press("p")
        await page.wait_for_idle()
        await pilot.pause()
        blocked = (page.status_text, chosen.calls["serve"], page.server_running)
        await pilot.press("b")
        await page.wait_for_idle()
        await pilot.pause()
        await pilot.press("p")
        await page.wait_for_idle()
        await pilot.pause()
        served = (page.status_text, chosen.calls["serve"], page.server_running)
        await pilot.press("p")
        await page.wait_for_idle()
        await pilot.press("q")
        return blocked, served

    blocked, served = await _with_page(body, source)
    return (
        blocked[0] == i18n.t("cli.tui.docs.need_build")
        and blocked[1] == 0
        and not blocked[2]
        and served[1] == 1
        and served[2]
        and PREVIEW_URL in served[0]
    )


async def _test_missing_toolchain_blocks_build_and_preview():
    source = StaticDocsSource(_view(ready=False, build=BUILT), url=PREVIEW_URL)

    async def body(app, page, pilot, chosen):
        await pilot.press("b")
        await page.wait_for_idle()
        await pilot.pause()
        build_status = page.status_text
        await pilot.press("p")
        await page.wait_for_idle()
        await pilot.pause()
        serve_status = page.status_text
        await pilot.press("q")
        return build_status, serve_status, dict(chosen.calls)

    build_status, serve_status, calls = await _with_page(body, source)
    reason = i18n.t("cli.tui.docs.toolchain_missing", detail="未找到 npm")
    return build_status == reason and serve_status == reason and calls["build"] == 0 and calls["serve"] == 0


async def _test_deploy_modal_defaults_to_dry_run():
    async def body(app, page, pilot, source):
        await _more(app, pilot, 0)
        screen = app.screen
        opened = type(screen).__name__
        labels = [str(screen.query_one(f"#choice-{index}", compat.Button).label) for index in range(2)]
        focused = getattr(app.focused, "id", "")
        screen.query_one("#choice-0", compat.Button).press()
        await page.wait_for_idle()
        await pilot.pause()
        dry_calls = list(source.deploys)
        dry_status = page.status_text
        page.request_deploy()
        await _wait_until(lambda: bool(app.screen.query("#choice-1")))
        await pilot.pause()
        app.screen.query_one("#choice-1", compat.Button).press()
        await page.wait_for_idle()
        await pilot.pause()
        await pilot.press("q")
        return opened, labels, focused, dry_calls, dry_status, list(source.deploys), page.status_text

    opened, labels, focused, dry_calls, dry_status, deploys, real_status = await _with_page(body)
    return (
        opened == "ChoiceScreen"
        and labels == [i18n.t("cli.tui.docs.deploy_dry_run"), i18n.t("cli.tui.docs.deploy_real")]
        and focused == "choice-0"
        and dry_calls == [(None, True)]
        and dry_status == i18n.t("cli.docs.deploy.dry_run", uploaded=0, deleted=0, skipped=0)
        and deploys == [(None, True), (None, False)]
        and PREVIEW_URL in real_status
    )


async def _test_deploy_failure_keeps_page_usable():
    source = StaticDocsSource(
        _view(build=BUILT),
        deploy_result=OperationResult(False, i18n.t("cli.tui.docs.deploy_failed", detail="远端拒绝"), "boom"),
    )

    async def body(app, page, pilot, chosen):
        page.request_deploy()
        await _wait_until(lambda: bool(app.screen.query("#choice-0")))
        app.screen.query_one("#choice-0", compat.Button).press()
        await page.wait_for_idle()
        await pilot.pause()
        status = page.status_text
        page.request_deploy()
        await _wait_until(lambda: bool(app.screen.query("#choice-0")))
        reopened = bool(app.screen.query("#choice-0"))
        await pilot.press("escape")
        await pilot.press("q")
        return status, reopened, list(chosen.deploys)

    status, reopened, deploys = await _with_page(body, source)
    return "boom" in status and reopened and deploys == [(None, True)]


async def _test_leaving_page_stops_preview():
    async def body(app, page, pilot, source):
        await pilot.press("p")
        await page.wait_for_idle()
        await pilot.pause()
        note = page.dirty_note()
        app.show_page("dashboard")
        stopped = await _wait_until(lambda: source.calls["stop"] >= 1)
        await pilot.pause()
        await pilot.press("q")
        return note, stopped, page.server_running, source.calls["stop"]

    note, stopped, running, stops = await _with_page(body)
    return note != "" and stopped and not running and stops >= 1


async def _test_reset_pending_reopens_modal():
    async def body(app, page, pilot, source):
        with mock.patch.object(compat.PendingConfirm, "debounce", 10.0):
            page._confirm.accept("deploy")
            page.request_deploy()
            await pilot.pause()
            blocked = len(app.screen_stack) == 1
            page.reset_pending()
            page.request_deploy()
        await _wait_until(lambda: bool(app.screen.query("#choice-0")))
        opened = bool(app.screen.query("#choice-0"))
        await pilot.press("escape")
        await pilot.press("q")
        return blocked, opened

    blocked, opened = await _with_page(body)
    return blocked and opened


async def _test_preview_start_failure_is_reported():
    source = StaticDocsSource(_view(build=BUILT), serve_error="端口被占用")

    async def body(app, page, pilot, chosen):
        await pilot.press("p")
        await page.wait_for_idle()
        await pilot.pause()
        status = page.status_text
        running = page.server_running
        await pilot.press("q")
        return status, running

    status, running = await _with_page(body, source)
    return i18n.t("cli.tui.docs.serve_failed", detail="端口被占用") == status and not running


async def _test_footer_fits_eighty_columns():
    async def body(app, page, pilot, source):
        footer = app.query_one(compat.Footer)
        keys = [child for child in footer.children if getattr(child, "action", "")]
        inside = bool(keys) and all(footer.region.contains_region(child.region) for child in keys)
        descriptions = {getattr(child, "description", "") for child in keys}
        await pilot.press("q")
        return inside, descriptions

    inside, descriptions = await _with_page(body, size=(80, 24))
    return inside and {i18n.t("cli.tui.app.bind_quit"), i18n.t("cli.tui.app.bind_help")} <= descriptions


DEV_URL = "http://127.0.0.1:5199/"


class _Lines:
    def __init__(self, lines: Sequence[str] = ()) -> None:
        self._lines = [line.encode() for line in lines]

    async def readline(self) -> bytes:
        return self._lines.pop(0) if self._lines else b""

    async def read(self) -> bytes:
        return b"".join(self._lines)

    def __aiter__(self):
        return self

    async def __anext__(self) -> bytes:
        if not self._lines:
            raise StopAsyncIteration
        return self._lines.pop(0)


class _DevProcess:
    def __init__(self, stdout: Sequence[str] = (), stderr: Sequence[str] = ()) -> None:
        self.stdout = _Lines(stdout)
        self.stderr = _Lines(stderr)
        self.returncode = None

    def terminate(self) -> None:
        self.returncode = 0

    def kill(self) -> None:
        self.returncode = -9

    async def wait(self) -> int:
        self.returncode = 0
        return 0


async def _test_dev_start_stop_and_open():
    source = StaticDocsSource(_view(build=BUILT), url=PREVIEW_URL, dev_url=DEV_URL)

    async def body(app, page, pilot, chosen):
        await pilot.press("e")
        await page.wait_for_idle()
        await pilot.pause()
        running = page.dev_running
        status = page.status_text
        url = page.preview_url
        with mock.patch("akaribot.cli.tui.docs.webbrowser.open", return_value=True) as opener:
            await pilot.press("o")
            await pilot.pause()
            opened = [call.args for call in opener.call_args_list]
        await pilot.press("e")
        await page.wait_for_idle()
        await pilot.pause()
        stopped = page.dev_running
        await pilot.press("q")
        return running, status, url, opened, stopped, dict(chosen.calls)

    running, status, url, opened, stopped, calls = await _with_page(body, source)
    return (
        running
        and status == i18n.t("cli.tui.docs.dev_ready", url=DEV_URL)
        and url == DEV_URL
        and opened == [(DEV_URL,)]
        and not stopped
        and calls["dev"] == 1
        and calls["stop_dev"] == 1
    )


async def _test_dev_and_preview_are_exclusive():
    source = StaticDocsSource(_view(build=BUILT), url=PREVIEW_URL, dev_url=DEV_URL)

    async def body(app, page, pilot, chosen):
        await pilot.press("p")
        await page.wait_for_idle()
        await pilot.pause()
        served = page.server_running
        await pilot.press("e")
        await page.wait_for_idle()
        await pilot.pause()
        switched = (page.dev_running, page.server_running, dict(chosen.calls))
        await pilot.press("p")
        await page.wait_for_idle()
        await pilot.pause()
        back = (page.dev_running, page.server_running, dict(chosen.calls))
        await pilot.press("q")
        return served, switched, back

    served, switched, back = await _with_page(body, source)
    return (
        served
        and switched[0]
        and not switched[1]
        and switched[2]["stop"] == 1
        and not back[0]
        and back[1]
        and back[2]["stop_dev"] == 1
    )


async def _test_dev_events_fill_log_panel():
    source = StaticDocsSource(
        _view(build=BUILT),
        dev_url=DEV_URL,
        dev_events=(
            {"event": "stage", "stage": "server"},
            {"event": "sync", "initial": True, "written": 3, "removed": 1, "duration_ms": 8},
            {"event": "warn", "code": "theme_manifest", "path": "/tmp/docs-theme.json"},
        ),
    )

    async def body(app, page, pilot, chosen):
        await pilot.press("e")
        await page.wait_for_idle()
        await pilot.pause()
        text = page.log_text
        synced = page.dev_synced
        pane = page.query_one("#log-pane", compat.VerticalScroll)
        visible = pane.display
        await pilot.press("q")
        return text, synced, visible

    text, synced, visible = await _with_page(body, source)
    return (
        i18n.t("cli.docs.dev.stage_server") in text
        and i18n.t("cli.tui.docs.dev_synced", count=4) in text
        and i18n.t("cli.docs.dev.warn.theme_manifest", path="/tmp/docs-theme.json") in text
        and synced == 4
        and visible
    )


async def _test_dev_start_failure_is_reported():
    source = StaticDocsSource(_view(build=BUILT), dev_url=DEV_URL, dev_error="端口被占用")

    async def body(app, page, pilot, chosen):
        await pilot.press("e")
        await page.wait_for_idle()
        await pilot.pause()
        status = page.status_text
        running = page.dev_running
        await pilot.press("q")
        return status, running, chosen.calls["dev"]

    status, running, calls = await _with_page(body, source)
    return i18n.t("cli.tui.docs.dev_failed", detail="端口被占用") == status and not running and calls == 1


async def _test_dev_requires_toolchain():
    source = StaticDocsSource(_view(ready=False, build=BUILT), dev_url=DEV_URL)

    async def body(app, page, pilot, chosen):
        await pilot.press("e")
        await page.wait_for_idle()
        await pilot.pause()
        status = page.status_text
        calls = chosen.calls["dev"]
        await pilot.press("q")
        return status, calls

    status, calls = await _with_page(body, source)
    return status == i18n.t("cli.tui.docs.toolchain_missing", detail="未找到 npm") and calls == 0


async def _test_leaving_page_stops_dev():
    source = StaticDocsSource(_view(build=BUILT), dev_url=DEV_URL)

    async def body(app, page, pilot, chosen):
        await pilot.press("e")
        await page.wait_for_idle()
        await pilot.pause()
        note = page.dirty_note()
        app.show_page("dashboard")
        stopped = await _wait_until(lambda: chosen.calls["stop_dev"] >= 1)
        await pilot.pause()
        await pilot.press("q")
        return note, stopped, page.dev_running

    note, stopped, running = await _with_page(body, source)
    return note != "" and stopped and not running


async def _test_subprocess_dev_streams_events():
    process = _DevProcess(
        [
            json.dumps({"event": "stage", "stage": "toolchain"}),
            json.dumps({"event": "sync", "initial": True, "written": 2, "removed": 0, "duration_ms": 5}),
            json.dumps({"event": "ready", "url": DEV_URL, "mode": "dev", "packages": ["core"]}),
            "vite ready",
        ]
    )
    source = SubprocessDocsSource(root=Path("/tmp"))
    events: list[dict] = []
    with mock.patch(
        "akaribot.cli.tui.docs.asyncio.create_subprocess_exec",
        new=mock.AsyncMock(return_value=process),
    ):
        url = await source.start_dev(events.append)
        await _wait_until(lambda: any(event.get("event") == "log" for event in events))
        await source.stop_dev()
    names = [event["event"] for event in events]
    return (
        url == DEV_URL
        and source.calls["dev"] == 1
        and source.calls["stop_dev"] == 1
        and names[:2] == ["stage", "sync"]
        and sum(1 for event in events if event.get("event") == "log") == 1
    )


@func_case
async def test_tui_docs(tester: Tester):
    """cli.tui.docs 文档包的列表、构建、预览与部署测试"""
    _use_cli_locale()
    await tester.test(_test_page_registered_in_navigation, "文档页注册至侧边栏与页面清单")
    await tester.test(_test_list_and_detail_show_package_fields, "列表与详情展示包字段")
    await tester.test(_test_search_filters_and_escape_clears, "搜索过滤与按 Esc 键清空")
    await tester.test(_test_space_select_all_and_clear, "空格选择、全选与清空")
    await tester.test(_test_build_passes_selected_keys_or_none, "构建仅传入选中 key，未选中时构建全部")
    await tester.test(_test_build_reuses_cached_output, "复用构建时状态栏明确说明")
    await tester.test(_test_build_streams_logs_into_panel, "构建日志逐行写入面板并可切换显示")
    await tester.test(_test_theme_sync_and_dependency_actions, "同步主题与安装依赖按钮写入状态与日志")
    await tester.test(_test_subprocess_theme_sync_and_dependency_messages, "子进程同步与依赖安装结果映射")
    await tester.test(_test_preview_start_stop_and_open, "预览启动与停止、URL 与浏览器打开")
    await tester.test(_test_preview_requires_build_first, "未构建时先提示构建")
    await tester.test(_test_missing_toolchain_blocks_build_and_preview, "Node 不可用时阻止构建与预览")
    await tester.test(_test_deploy_modal_defaults_to_dry_run, "部署确认框默认试运行并区分正式部署")
    await tester.test(_test_deploy_failure_keeps_page_usable, "部署失败后界面仍可用")
    await tester.test(_test_leaving_page_stops_preview, "离开页面停止预览服务")
    await tester.test(_test_reset_pending_reopens_modal, "reset_pending 清除防抖状态")
    await tester.test(_test_preview_start_failure_is_reported, "预览启动失败写入状态栏")
    await tester.test(_test_footer_fits_eighty_columns, "80 列宽度下页脚完整显示")
    await tester.test(_test_dev_start_stop_and_open, "开发预览启动与停止、URL 与浏览器打开")
    await tester.test(_test_dev_and_preview_are_exclusive, "开发预览与静态预览互斥")
    await tester.test(_test_dev_events_fill_log_panel, "开发模式事件写入日志面板与状态")
    await tester.test(_test_dev_start_failure_is_reported, "开发预览启动失败写入状态栏")
    await tester.test(_test_dev_requires_toolchain, "Node 不可用时阻止开发预览")
    await tester.test(_test_leaving_page_stops_dev, "离开页面停止开发预览")
    await tester.test(_test_subprocess_dev_streams_events, "子进程开发模式转发事件与就绪地址")
    return tester
