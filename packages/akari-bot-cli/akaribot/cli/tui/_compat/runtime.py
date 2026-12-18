"""TUI 应用运行入口、致命异常崩溃报告、无界面测试上下文与状态日志混入。"""

from __future__ import annotations

import asyncio
import datetime
import platform
import sys
import threading
import traceback
from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from akaribot.cli import i18n
from akaribot.cli.tui._compat.base import (
    App,
    ComposeResult,
    Horizontal,
    NoMatches,
    Pilot,
    Static,
    VerticalScroll,
    WorkerFailed,
    events,
    plain_text,
    textual_version,
)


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
    try:
        fatal_header = i18n.t("cli.tui.runtime.fatal_header")
    except Exception:  # noqa: BLE001 - 崩溃报告生成期间 i18n 不可用时保留基础标题。
        fatal_header = "=== AkariBot TUI ==="
    header_lines = [fatal_header]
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
