"""开发页的测试执行、脚手架表单与完整输出展示测试。"""

import asyncio
import json
import shutil
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from akaribot.cli import i18n
from akaribot.cli.tui import _compat as compat
from akaribot.cli.tui import cli_process
from akaribot.cli.tui.app import TuiApp
from akaribot.cli.tui.dev import (
    ACTION_NEW,
    ACTION_TEST,
    TARGET_ADAPTER,
    TARGET_MODULE,
    ActionResult,
    DevPackage,
    DevPage,
    DevSnapshot,
    StaticDevSource,
    SubprocessDevSource,
)
from akaribot.testing import Tester, func_case

WORKSPACE = "/tmp/akari-dev-workspace"
INSTANCE = "/tmp/akari-dev-instance"
SNAPSHOT = DevSnapshot(instance_root=INSTANCE, workspace_root=WORKSPACE, workspace_exists=True)
TEST_TARGET = "packages/akari-bot-cli/tests/test_tui_dev_actions.py"
TEST_OUTPUT = ("collected 3 items", "3 passed")
FAILED_OUTPUT = ("collected 2 items", "1 failed", "AssertionError: boom")
LONG_OUTPUT = tuple(f"用例行 {index:03d}" for index in range(1, 201))
FOLLOW_OUTPUT = tuple(f"line {index:03d}" for index in range(1, 41))
FRAGMENT = Path(__file__).resolve().parents[1] / "fixtures" / "i18n_fragments" / "dev.json"
# 使用独立命名空间，避免其他测试重建语言快照后覆盖该用例的固定文案。
LOCALE_NAMESPACE = "akaribot-cli-dev-actions"
PAGE_CONTROLS = (
    "refresh",
    "run-tests",
    "test-path",
    "new-package",
    "set-workspace",
    "focus-output",
    "action-output-title",
    "action-output",
    "action-output-text",
)
# 新建包的输入项均位于按 n 键打开的对话框中。
DIALOG_CONTROLS = (
    "new-name",
    "new-kind",
    "new-config",
    "new-database",
    "new-tests",
    "new-dir",
    "new-confirm",
    "new-close",
)
_KEEP_ALIVE: list[TemporaryDirectory] = []


def _merged_locale_dir() -> Path:
    # 合并文案片段，构造测试使用的语言快照。
    holder = TemporaryDirectory(prefix="akari-dev-locale-")
    _KEEP_ALIVE.append(holder)
    root = Path(holder.name)
    for path in Path(i18n.locales_dir()).glob("*.json"):
        # 仅复制文件内容，避免将只读权限一并复制到临时目录。
        shutil.copyfile(path, root / path.name)
    target = root / "zh_cn.json"
    document = json.loads(target.read_text(encoding="utf-8"))
    document.update(json.loads(FRAGMENT.read_text(encoding="utf-8")))
    target.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    return root


def _use_cli_locale() -> None:
    # 首次读取会初始化包内语言快照，需要先完成初始化再注入测试快照。
    i18n.t("cli.tui.common.status_ready")
    i18n.build_locale_snapshot(list(i18n.SUPPORTED_LOCALES), [str(_merged_locale_dir())], LOCALE_NAMESPACE)
    i18n.connect_locale_snapshot(LOCALE_NAMESPACE)


def _output_pane(page) -> compat.VerticalScroll:
    return page.query_one("#action-output", compat.VerticalScroll)


def _output_widget(page) -> compat.Static:
    return page.query_one("#action-output-text", compat.Static)


def _output_shown(page) -> str:
    return str(_output_widget(page).render())


def _source(**kwargs) -> StaticDevSource:
    params = {
        "snapshot": SNAPSHOT,
        "action_lines": TEST_OUTPUT,
        "action_result": ActionResult(ok=True, message="stub exit=0"),
    }
    params.update(kwargs)
    return StaticDevSource(**params)


async def _with_page(body, source: StaticDevSource | None = None, size: tuple[int, int] = (120, 44)):
    chosen = source if source is not None else _source()
    app = TuiApp(
        sources={"dev": chosen},
        initial_page="dev",
        boot_started_at=time.monotonic(),
        mascot_provider=None,
    )
    async with compat.app_test(app, size=size) as pilot:
        page = app.page("dev")
        await page.wait_for_idle()
        await pilot.pause()
        return await body(app, page, pilot, chosen)


async def _wait_until(predicate, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        await asyncio.sleep(0.01)
    return False


def _set_input(page, selector: str, value: str) -> None:
    page.query_one(selector, compat.Input).value = value


async def _test_keys_and_controls_are_present():
    async def body(app, page, pilot, source):
        keys = {binding.key for binding in DevPage.BINDINGS}
        shown = {binding.key for binding in DevPage.BINDINGS if binding.show}
        missing = [name for name in PAGE_CONTROLS if len(page.query(f"#{name}")) != 1]
        active = set(app.screen.active_bindings)
        await pilot.press("n")
        await pilot.pause()
        missing += [name for name in DIALOG_CONTROLS if len(app.screen.query(f"#{name}")) != 1]
        await pilot.press("escape")
        await pilot.pause()
        await pilot.press("q")
        return keys, shown, missing, active

    keys, shown, missing, active = await _with_page(body)

    return (
        {"t", "n", "escape", "r", "o"} <= keys
        and {"t", "n", "r", "o"} <= shown
        and "escape" not in shown
        and not missing
        and {"t", "n", "o"} <= active
    )


async def _test_refresh_keeps_row_highlighted():
    # ListView 仅在 index 变化时更新高亮，重建包清单后选中行必须保持高亮。
    packages = (
        DevPackage(dist="akari-bot-core", name="core", kind="core", version="0.1.0"),
        DevPackage(dist="akari-bot-module-wiki", name="wiki", kind="module", version="0.2.0"),
    )
    source = _source(
        snapshot=DevSnapshot(
            instance_root=INSTANCE,
            workspace_root=WORKSPACE,
            workspace_exists=True,
            packages=packages,
        )
    )

    async def body(app, page, pilot, chosen):
        list_view = page.query_one("#package-list", compat.ListView)
        list_view.index = 1
        await pilot.pause()
        target = list_view.index
        before = [bool(item.highlighted) for item in list_view.children]
        page.refresh_snapshot()
        await page.wait_for_idle()
        await pilot.pause()
        after = (list_view.index, [bool(item.highlighted) for item in list_view.children])
        await pilot.press("q")
        return target, before, after

    target, before, after = await _with_page(body, source)

    def only(flags, index):
        return index is not None and flags[index] is True and sum(flags) == 1

    return only(before, target) and after[0] == target and only(after[1], target)


async def _test_run_tests_streams_output():
    async def body(app, page, pilot, source):
        _set_input(page, "#test-path", TEST_TARGET)
        await pilot.press("t")
        await page.wait_for_idle()
        await pilot.pause()
        actions = source.actions
        lines = page.action_lines()
        output = page.action_output_text
        shown = _output_shown(page)
        title = page.output_title_text
        status = page.status_text
        result = page.action_result
        await pilot.press("q")
        return actions, lines, output, shown, title, status, result

    actions, lines, output, shown, title, status, result = await _with_page(body)
    return (
        actions == [(ACTION_TEST, {"args": (TEST_TARGET,), "cwd": WORKSPACE})]
        and lines == TEST_OUTPUT
        and output == "\n".join(TEST_OUTPUT)
        and shown == output
        and title == i18n.t("cli.tui.dev.output_title", count=len(TEST_OUTPUT))
        and result is not None
        and result.returncode == 0
        and "exit=0" in status
        and i18n.t("cli.tui.dev.status_next_step") in status
        and all(line not in status for line in TEST_OUTPUT)
    )


async def _test_second_press_while_running_is_ignored():
    source = _source(hold=True)

    async def body(app, page, pilot, chosen):
        await pilot.press("t")
        started = await _wait_until(lambda: chosen.calls["action"] == 1)
        await pilot.press("t")
        await pilot.press("n")
        await pilot.pause()
        during = (chosen.calls["action"], page.action_kind, page.new_form_open)
        chosen.gate.set()
        await page.wait_for_idle()
        await pilot.pause()
        await pilot.press("q")
        return started, during, page.action_kind

    started, during, after = await _with_page(body, source)
    return started and during == (1, ACTION_TEST, False) and after == ""


async def _test_failed_status_is_conclusion_only():
    source = _source(
        action_lines=FAILED_OUTPUT,
        action_result=ActionResult(ok=False, returncode=7, detail="\n".join(FAILED_OUTPUT)),
    )

    async def body(app, page, pilot, chosen):
        await pilot.press("t")
        await page.wait_for_idle()
        await pilot.pause()
        result = page.action_result
        lines = page.action_lines()
        status = page.status_text
        title = page.output_title_text
        shown = _output_shown(page)
        await pilot.press("q")
        return result, lines, status, title, shown

    result, lines, status, title, shown = await _with_page(body, source)

    return (
        result is not None
        and not result.ok
        and result.returncode == 7
        and lines == FAILED_OUTPUT
        and result.detail == "\n".join(FAILED_OUTPUT)
        and status
        == i18n.t("cli.tui.dev.status_separator").join(
            (i18n.t("cli.tui.dev.status_action_failed", code=7), i18n.t("cli.tui.dev.status_next_step"))
        )
        and "失败" in status
        and "7" in status
        and all(line not in status for line in FAILED_OUTPUT)
        and title == i18n.t("cli.tui.dev.output_title", count=len(FAILED_OUTPUT))
        and shown == "\n".join(FAILED_OUTPUT)
    )


async def _test_long_output_is_fully_kept_and_scrollable():
    source = _source(action_lines=LONG_OUTPUT)

    async def body(app, page, pilot, chosen):
        await pilot.press("t")
        await page.wait_for_idle()
        await pilot.pause()
        pane = _output_pane(page)
        widget = _output_widget(page)
        kept = len(page.action_lines())
        rendered = _output_shown(page).split("\n")
        rows = widget.virtual_size.height
        pane_rows = pane.virtual_size.height
        await pilot.press("o")
        await pilot.pause()
        focused = pane.has_focus
        await pilot.press("home")
        await pilot.pause()
        top = pane.scroll_offset.y
        first_visible = pane.region.contains(widget.region.x, widget.region.y)
        tail_visible_at_top = pane.region.contains(widget.region.x, widget.region.bottom)
        first_row = widget.render_line(0).text.rstrip()
        await pilot.press("pagedown")
        await pilot.pause()
        paged = pane.scroll_offset.y
        await pilot.press("end")
        await pilot.pause()
        bottom = pane.is_vertical_scroll_end
        bottom_offset = pane.scroll_offset.y
        tail_visible = pane.region.contains(widget.region.x, widget.region.bottom)
        first_visible_at_end = pane.region.contains(widget.region.x, widget.region.y)
        last_row = widget.render_line(widget.region.height - 1).text.rstrip()
        await pilot.press("q")
        return (
            kept,
            rendered,
            rows,
            pane_rows,
            focused,
            top,
            first_visible,
            tail_visible_at_top,
            first_row,
            paged,
            bottom,
            bottom_offset,
            tail_visible,
            first_visible_at_end,
            last_row,
        )

    values = await _with_page(body, source)
    (
        kept,
        rendered,
        rows,
        pane_rows,
        focused,
        top,
        first_visible,
        tail_visible_at_top,
        first_row,
        paged,
        bottom,
        bottom_offset,
        tail_visible,
        first_visible_at_end,
        last_row,
    ) = values
    return (
        kept == 200
        and len(rendered) == 200
        and rendered[0] == LONG_OUTPUT[0]
        and rendered[-1] == LONG_OUTPUT[-1]
        and rows == 200
        and pane_rows >= 200
        and focused
        and top == 0
        and first_visible
        and not tail_visible_at_top
        and first_row == LONG_OUTPUT[0]
        and paged > 0
        and bottom
        and bottom_offset > 0
        and tail_visible
        and not first_visible_at_end
        and last_row == LONG_OUTPUT[-1]
    )


async def _test_follow_pauses_on_scroll_back_and_resumes():
    source = _source(action_lines=(), hold=True)

    async def body(app, page, pilot, chosen):
        await pilot.press("t")
        started = await _wait_until(lambda: chosen.calls["action"] == 1)
        for line in FOLLOW_OUTPUT:
            chosen.emit(line)
        pane = _output_pane(page)
        widget = _output_widget(page)
        pinned = await _wait_until(lambda: pane.is_vertical_scroll_end)
        pinned_tail = pane.region.contains(widget.region.x, widget.region.bottom)
        await pilot.press("o")
        await pilot.pause()
        entered = pane.has_focus
        await pilot.press("home")
        await pilot.pause()
        detached = not pane.is_vertical_scroll_end
        chosen.emit("line 041")
        await pilot.pause()
        held_offset = pane.scroll_offset.y
        paused_title = i18n.t("cli.tui.dev.status_separator").join(
            (i18n.t("cli.tui.dev.output_title", count=len(FOLLOW_OUTPUT) + 1), i18n.t("cli.tui.dev.output_paused"))
        )
        announced = page.output_title_text == paused_title
        await pilot.press("end")
        await pilot.pause()
        chosen.emit("line 042")
        following = await _wait_until(
            lambda: pane.is_vertical_scroll_end and pane.region.contains(widget.region.x, widget.region.bottom)
        )
        resumed_title = page.output_title_text
        chosen.gate.set()
        await page.wait_for_idle()
        await pilot.pause()
        finished_title = page.output_title_text
        await pilot.press("q")
        return (
            started,
            pinned,
            pinned_tail,
            entered,
            detached,
            held_offset,
            announced,
            following,
            resumed_title,
            finished_title,
        )

    values = await _with_page(body, source)
    started, pinned, pinned_tail, entered, detached, held_offset = values[:6]
    announced, following, resumed_title, finished_title = values[6:]
    counted = i18n.t("cli.tui.dev.output_title", count=len(FOLLOW_OUTPUT) + 2)
    # 向上滚动后需要暂停自动滚动，按 End 键后恢复。
    return (
        started
        and pinned
        and pinned_tail
        and entered
        and detached
        and held_offset == 0
        and announced
        and following
        and resumed_title == counted
        and finished_title == counted
    )


def _test_fragment_texts_are_active():
    document = json.loads(FRAGMENT.read_text(encoding="utf-8"))
    # 验证注入快照中的文案与测试片段一致。
    return all(i18n.t(key) == value for key, value in document.items())


async def _test_empty_output_hint():
    async def body(app, page, pilot, source):
        pane = _output_pane(page)
        hidden = not pane.display
        hint_at_mount = _output_shown(page)
        page.query_one("#focus-output", compat.Button).press()
        await pilot.pause()
        shown = pane.display
        focused = pane.has_focus
        hint = _output_shown(page)
        title = page.output_title_text
        await pilot.press("q")
        return hidden, hint_at_mount, shown, focused, hint, title

    hidden, hint_at_mount, shown, focused, hint, title = await _with_page(body)

    return (
        hidden
        and hint_at_mount == i18n.t("cli.tui.dev.output_empty")
        and shown
        and focused
        and hint == i18n.t("cli.tui.dev.output_empty")
        and title == i18n.t("cli.tui.dev.output_title", count=0)
    )


class _FakeStdout:
    # 模拟标准输出按行异步返回字节，与 asyncio 子进程接口一致。
    def __init__(self, lines: tuple[str, ...]) -> None:
        self._lines = lines

    def __aiter__(self):
        return self._iterate()

    async def _iterate(self):
        for line in self._lines:
            yield f"{line}\n".encode()


class _FakeProcess:
    def __init__(self, lines: tuple[str, ...]) -> None:
        self.stdout = _FakeStdout(lines)

    async def wait(self) -> int:
        return 0


async def _test_stream_detail_keeps_full_output():
    lines = tuple(f"line {index:03d}" for index in range(1, 61))
    received: list[str] = []
    detail: list[str] = []
    returncode = await SubprocessDevSource._pump(_FakeProcess(lines), received.append, detail)
    return returncode == 0 and received == list(lines) and detail == list(lines) and len(detail) > 40


async def _test_new_form_rejects_invalid_names():
    async def body(app, page, pilot, source):
        await pilot.press("n")
        await pilot.pause()
        opened = page.new_form_open
        rejected = []
        for candidate in ("", "bad name", "bad/name", "bad\\name"):
            _set_input(app.screen, "#new-name", candidate)
            await pilot.press("enter")
            await pilot.pause()
            rejected.append((bool(page.new_hint_text), page.new_form_open))
        await pilot.press("q")
        return opened, rejected, source.calls["action"], source.actions

    opened, rejected, action_calls, actions = await _with_page(body)
    return opened and all(hint and still_open for hint, still_open in rejected) and action_calls == 0 and actions == []


async def _test_new_form_shows_skeleton_hint():
    async def body(app, page, pilot, source):
        await pilot.press("n")
        await pilot.pause()
        hint = page.new_hint_text
        label = str(app.screen.query_one("#new-kind", compat.Button).label)
        await pilot.press("escape")
        await pilot.pause()
        await pilot.press("q")
        return hint, label

    hint, label = await _with_page(body)
    return (
        hint == i18n.t("cli.tui.dev.new_skeleton_hint")
        and "${" not in hint
        and label == i18n.t("cli.tui.dev.new_kind_toggle", kind=i18n.t("cli.tui.dev.new_kind_module"))
    )


async def _test_kind_toggle_switches_label():
    async def body(app, page, pilot, source):
        await pilot.press("n")
        await pilot.pause()
        module_label = str(app.screen.query_one("#new-kind", compat.Button).label)
        app.screen.query_one("#new-kind", compat.Button).press()
        await pilot.pause()
        adapter_label = str(app.screen.query_one("#new-kind", compat.Button).label)
        adapter_disabled = app.screen.query_one("#new-database", compat.Checkbox).disabled
        app.screen.query_one("#new-kind", compat.Button).press()
        await pilot.pause()
        back = str(app.screen.query_one("#new-kind", compat.Button).label)
        module_disabled = app.screen.query_one("#new-database", compat.Checkbox).disabled
        await pilot.press("q")
        return module_label, adapter_label, adapter_disabled, back, module_disabled

    module_label, adapter_label, adapter_disabled, back, module_disabled = await _with_page(body)
    return (
        module_label == i18n.t("cli.tui.dev.new_kind_toggle", kind=i18n.t("cli.tui.dev.new_kind_module"))
        and adapter_label == i18n.t("cli.tui.dev.new_kind_toggle", kind=i18n.t("cli.tui.dev.new_kind_adapter"))
        and adapter_disabled is True
        and back == module_label
        and module_disabled is False
    )


async def _test_new_form_submits_adapter():
    async def body(app, page, pilot, source):
        await pilot.press("n")
        await pilot.pause()
        _set_input(app.screen, "#new-name", "demo")
        app.screen.query_one("#new-kind", compat.Button).press()
        await pilot.pause()
        adapter_label = str(app.screen.query_one("#new-kind", compat.Button).label)
        # 切换类型后焦点仍在按钮上，需要聚焦名称输入框后再按 Enter 键提交。
        compat.focus_now(app.screen.query_one("#new-name", compat.Input))
        await pilot.press("enter")
        await page.wait_for_idle()
        await pilot.pause()
        actions = source.actions
        form_open = page.new_form_open
        # 对话框关闭后焦点回到页面内，避免焦点悬空。
        focused = app.focused
        hidden_focus = focused is None or page not in focused.ancestors_with_self
        await pilot.press("q")
        return actions, adapter_label, form_open, hidden_focus

    actions, adapter_label, form_open, hidden_focus = await _with_page(body)
    return (
        actions
        == [
            (
                ACTION_NEW,
                {
                    "name": "demo",
                    "target": TARGET_ADAPTER,
                    "directory": "",
                    "config": False,
                    "database": False,
                    "tests": True,
                    "cwd": WORKSPACE,
                },
            )
        ]
        and adapter_label == i18n.t("cli.tui.dev.new_kind_toggle", kind=i18n.t("cli.tui.dev.new_kind_adapter"))
        and form_open is False
        and not hidden_focus
    )


async def _test_new_form_carries_switches():
    async def body(app, page, pilot, source):
        await pilot.press("n")
        await pilot.pause()
        _set_input(app.screen, "#new-name", "demo")
        app.screen.query_one("#new-config", compat.Checkbox).value = True
        app.screen.query_one("#new-database", compat.Checkbox).value = True
        app.screen.query_one("#new-tests", compat.Checkbox).value = False
        await pilot.pause()
        await pilot.press("enter")
        await page.wait_for_idle()
        await pilot.pause()
        actions = source.actions
        await pilot.press("q")
        return actions

    actions = await _with_page(body)
    return actions == [
        (
            ACTION_NEW,
            {
                "name": "demo",
                "target": TARGET_MODULE,
                "directory": "",
                "config": True,
                "database": True,
                "tests": False,
                "cwd": WORKSPACE,
            },
        )
    ]


def _test_production_source_builds_argv():
    source = SubprocessDevSource(root=INSTANCE, timeout=5.0)
    module_params = {
        "name": "demo",
        "target": TARGET_MODULE,
        "directory": "packages/modules",
        "config": True,
        "database": True,
        "tests": True,
    }
    adapter_params = {"name": "demo", "target": TARGET_ADAPTER, "directory": "", "config": False}
    return (
        source._action_argv(ACTION_TEST, {"args": (TEST_TARGET, "--ci")})
        == cli_process.cli_argv("test", TEST_TARGET, "--ci")
        and source._action_argv(ACTION_TEST, {"args": ()}) == cli_process.cli_argv("test")
        # 子进程与界面共用终端，需要使用 --non-interactive 防止交互提示占用输入与输出。
        # 3 个开关需要明确传入参数值，未勾选时用 --no-* 覆盖 CLI 默认值。
        and source._action_argv(ACTION_NEW, module_params)
        == cli_process.cli_argv(
            "new",
            "module",
            "demo",
            "--non-interactive",
            "--config",
            "--database",
            "--tests",
            "--dir",
            "packages/modules",
        )
        # new adapter 未提供 database 与 tests 选项，调用时必须省略模块专用参数。
        and source._action_argv(ACTION_NEW, adapter_params)
        == cli_process.cli_argv("new", "adapter", "demo", "--non-interactive", "--no-config")
        and source._action_cwd({"cwd": WORKSPACE}) == WORKSPACE
        and source._action_cwd({}) == str(source.root)
    )


async def _test_new_success_reloads_packages():
    async def body(app, page, pilot, source):
        await _wait_until(lambda: source.calls["load"] >= 1)
        before = source.calls["load"]
        await pilot.press("n")
        await pilot.pause()
        _set_input(app.screen, "#new-name", "demo")
        await pilot.press("enter")
        await page.wait_for_idle()
        await pilot.pause()
        after = source.calls["load"]
        result = page.action_result
        await pilot.press("q")
        return before, after, result

    before, after, result = await _with_page(body)
    return after == before + 1 and result is not None and result.ok


async def _test_new_failure_keeps_cache():
    source = _source(action_result=ActionResult(ok=False, returncode=1, message="stub exit=1"))

    async def body(app, page, pilot, chosen):
        await _wait_until(lambda: chosen.calls["load"] >= 1)
        before = chosen.calls["load"]
        await pilot.press("n")
        await pilot.pause()
        _set_input(app.screen, "#new-name", "demo")
        await pilot.press("enter")
        await page.wait_for_idle()
        await pilot.pause()
        after = chosen.calls["load"]
        await pilot.press("q")
        return before, after

    before, after = await _with_page(body, source)
    return after == before


async def _test_escape_cancels_running_action():
    source = _source(hold=True)

    async def body(app, page, pilot, chosen):
        await pilot.press("t")
        started = await _wait_until(lambda: chosen.calls["action"] == 1)
        await pilot.press("escape")
        await page.wait_for_idle()
        await pilot.pause()
        result = page.action_result
        await pilot.press("q")
        return started, chosen.cancelled, chosen.calls["cancel"], result, page.action_kind

    started, cancelled, cancel_calls, result, kind = await _with_page(body, source)
    return (
        started
        and cancelled == [ACTION_TEST]
        and cancel_calls == 1
        and result is not None
        and result.cancelled
        and not result.ok
        and kind == ""
    )


async def _test_escape_on_idle_page_leaves_source_alone():
    async def body(app, page, pilot, source):
        await pilot.press("escape")
        await pilot.pause()
        idle_calls = source.calls["cancel"]
        await pilot.press("n")
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        await pilot.press("q")
        return idle_calls, source.calls["cancel"], page.new_form_open

    idle_calls, total_calls, form_open = await _with_page(body)
    return idle_calls == 0 and total_calls == 0 and form_open is False


async def _test_workspace_dialog_syncs_root():
    async def body(app, page, pilot, source):
        await pilot.press("w")
        await pilot.pause()
        prefilled = app.screen.query_one("#prompt-input", compat.Input).value
        _set_input(app.screen, "#prompt-input", "/tmp/akari-dev-next")
        app.screen.query_one("#prompt-confirm", compat.Button).press()
        waited = await _wait_until(lambda: source.calls["load"] >= 2)
        await page.wait_for_idle()
        await pilot.pause()
        await pilot.press("q")
        return prefilled, list(source.workspace_calls), source.calls["load"], page.status_text, waited

    prefilled, calls, loads, status, waited = await _with_page(body)
    return (
        waited
        and prefilled == WORKSPACE
        and calls == ["/tmp/akari-dev-next"]
        and loads >= 2
        and status == "stub workspace saved"
    )


async def _test_workspace_failure_keeps_cache():
    running = i18n.t("cli.tui.dev.status_workspace_running")

    async def body(app, page, pilot, source):
        await pilot.press("w")
        await pilot.pause()
        _set_input(app.screen, "#prompt-input", "/tmp/akari-dev-denied")
        app.screen.query_one("#prompt-confirm", compat.Button).press()
        await _wait_until(lambda: page.status_text != running)
        await page.wait_for_idle()
        await pilot.pause()
        await pilot.press("q")
        return page.status_text, list(source.workspace_calls), source.calls["load"]

    source = _source(workspace_result=(False, "拒绝写入"))
    status, calls, loads = await _with_page(body, source)
    return calls == ["/tmp/akari-dev-denied"] and loads == 1 and "拒绝写入" in status


@func_case
async def test_tui_dev_actions(tester: Tester):
    """cli.tui.dev 运行测试与生成脚手架的操作测试"""
    _use_cli_locale()
    await tester.test(_test_keys_and_controls_are_present, "快捷键与按钮齐备且在页脚生效")
    await tester.test(_test_refresh_keeps_row_highlighted, "刷新后选中包仍然高亮")
    await tester.test(_test_run_tests_streams_output, "按 t 键运行测试并逐行显示输出")
    await tester.test(_test_second_press_while_running_is_ignored, "操作运行中再按 t 键时忽略重复启动")
    await tester.test(_test_failed_status_is_conclusion_only, "失败时状态栏仅显示结论，完整输出保留在输出区")
    await tester.test(_test_long_output_is_fully_kept_and_scrollable, "200 行输出全部保留且可滚动至首行与末行")
    await tester.test(
        _test_follow_pauses_on_scroll_back_and_resumes, "运行中保持底部跟随，向上滚动时暂停，按 End 键恢复"
    )
    await tester.test(_test_empty_output_hint, "输出为空时输出区显示暂无输出提示")
    await tester.test(_test_fragment_texts_are_active, "片段文件中的文案键均已加载生效")
    await tester.test(_test_stream_detail_keeps_full_output, "生产数据源的详情保留完整输出")
    await tester.test(_test_new_form_rejects_invalid_names, "名称无效时仅显示提示且保持对话框打开")
    await tester.test(_test_new_form_shows_skeleton_hint, "表单提示写明仅生成最小结构")
    await tester.test(_test_kind_toggle_switches_label, "类型按钮在模块与适配器之间切换")
    await tester.test(_test_new_form_submits_adapter, "表单选择适配器后正确提交")
    await tester.test(_test_new_form_carries_switches, "3 个开关选项正确传入生成参数")
    await tester.test(_test_production_source_builds_argv, "生产数据源生成的命令行参数格式")
    await tester.test(_test_new_success_reloads_packages, "新建成功后刷新包清单")
    await tester.test(_test_new_failure_keeps_cache, "新建失败时保留原有包清单缓存")
    await tester.test(_test_workspace_dialog_syncs_root, "工作区对话框写入工作区根目录并刷新清单")
    await tester.test(_test_workspace_failure_keeps_cache, "工作区写入失败时保留原有清单并显示原因")
    await tester.test(_test_escape_cancels_running_action, "按 Esc 键终止运行中的测试")
    await tester.test(_test_escape_on_idle_page_leaves_source_alone, "空闲时按 Esc 键不调用数据源")
    return tester
