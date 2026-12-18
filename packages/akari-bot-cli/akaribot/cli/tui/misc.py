from __future__ import annotations

import asyncio
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from akaribot.cli import i18n
from akaribot.cli.tui import _compat as compat
from akaribot.cli.tui import layout_tree
from akaribot.cli.tui.client import CliClient, OperationResult

MIGRATE_TIMEOUT_SECONDS = 1800.0
# 迁移计划输出通常较长，预览输出使用独立的截断上限。
DRY_RUN_OUTPUT_LIMIT = 4000
OUTPUT_LINES = 6

CHOICE_MIGRATE = "migrate"
CHOICE_DRY_RUN = "dry-run"
# 请求防抖键与项目路径分离，避免同名值覆盖防抖记录。
MIGRATE_REQUEST = "migrate-request"


MIGRATE_SWITCHES = (
    ("--skip-install", "cli.tui.misc.option_skip_install"),
    ("--no-venv", "cli.tui.misc.option_no_venv"),
    ("--force", "cli.tui.misc.option_force"),
    ("--offline", "cli.tui.misc.option_offline"),
)


def _option_id(flag: str) -> str:
    return f"option-{flag.removeprefix('--')}"


@runtime_checkable
class MiscSource(Protocol):
    """项目迁移数据源接口。"""

    def migrate_legacy(self, project: str, *, dry_run: bool = False, flags: Sequence[str] = ()) -> OperationResult:
        """将旧版项目迁移至当前实例。``dry_run`` 为 ``True`` 时仅预览，``flags`` 为附加的 CLI 参数。"""


class StaticMiscSource:
    """用于测试的静态数据源。

    :param result: ``migrate_legacy`` 的返回值。默认为成功。
    """

    def __init__(self, result: OperationResult | None = None) -> None:
        self._result = result or OperationResult(True, i18n.t("cli.tui.misc.stub_migrate_ok"), "stub")
        self.calls = {"migrate": 0}
        self.migrated: list[tuple[str, bool, tuple[str, ...]]] = []

    def migrate_legacy(self, project: str, *, dry_run: bool = False, flags: Sequence[str] = ()) -> OperationResult:
        """参见 :meth:`MiscSource.migrate_legacy`。"""
        self.calls["migrate"] += 1
        self.migrated.append((project, dry_run, tuple(flags)))
        return self._result


class SubprocessMiscSource:
    """通过 ``akaribot migrate legacy`` 执行项目迁移。

    :param root: 实例根目录。默认按 ``AKARI_INSTANCE_DIR`` 与向上查找定位。
    :param timeout: 迁移子进程的超时秒数。
    :param runner: 子进程执行函数，签名与 :func:`subprocess.run` 相同，测试可注入。
    """

    def __init__(
        self,
        *,
        root: Path | str | None = None,
        timeout: float = MIGRATE_TIMEOUT_SECONDS,
        runner: Callable[..., Any] | None = None,
    ) -> None:
        self.timeout = timeout
        self.calls = {"migrate": 0}
        self._client = CliClient(root=root, timeout=timeout, runner=runner)

    @property
    def root(self) -> Path:
        """返回实例根目录，依次采用指定路径、当前实例与自动定位结果。"""
        return self._client.root

    def migrate_legacy(self, project: str, *, dry_run: bool = False, flags: Sequence[str] = ()) -> OperationResult:
        """参见 :meth:`MiscSource.migrate_legacy`。"""
        self.calls["migrate"] += 1
        label = i18n.t("cli.tui.misc.label_dry_run" if dry_run else "cli.tui.misc.label_migrate")
        # 必须明确指定 --instance，确保迁移目标为界面当前实例。
        args = ["migrate", "legacy", project, "--instance", str(self.root)]
        if dry_run:
            args.append("--dry-run")
        args.extend(flags)
        limit = DRY_RUN_OUTPUT_LIMIT if dry_run else 400
        return self._client.run_operation(
            args,
            label=label,
            timeout=self.timeout,
            tail_limit=limit,
            timeout_message=i18n.t("cli.tui.misc.timeout", label=label, seconds=f"{self.timeout:g}"),
        )


class MiscPage(compat.StatusLogMixin, compat.Vertical):
    """迁移页控件。

    :param source: 数据源，默认为 :class:`SubprocessMiscSource`。
    """

    DEFAULT_CSS = """
    MiscPage {
        layout: vertical;
        height: 1fr;
    }
    MiscPage #misc-body {
        height: 1fr;
    }
    MiscPage #misc-hint {
        height: 4;
        padding: 0 1;
        color: $text-muted;
    }
    MiscPage #migrate-options {
        height: 1;
        padding: 0 0 0 1;
    }
    MiscPage #migrate-options Checkbox {
        width: auto;
        height: 1;
        border: none;
        padding: 0;
        margin: 0 1 0 0;
    }
    MiscPage #actions {
        height: 3;
        padding: 0 1;
    }
    MiscPage #actions Button {
        margin: 0 1 0 0;
    }
    MiscPage #actions Button:last-child {
        margin: 0;
    }
    MiscPage #migrate-output {
        height: 8;
        border: round $primary;
        padding: 0 1;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    """ + compat.status_log_css("MiscPage")

    BINDINGS = compat.bindings(
        ("enter", "migrate", i18n.t("cli.tui.misc.bind_migrate")),
        ("p", "dry_run", i18n.t("cli.tui.misc.bind_dry_run")),
        ("1", "toggle_option(0)", i18n.t("cli.tui.misc.option_skip_install"), False),
        ("2", "toggle_option(1)", i18n.t("cli.tui.misc.option_no_venv"), False),
        ("3", "toggle_option(2)", i18n.t("cli.tui.misc.option_force"), False),
        ("4", "toggle_option(3)", i18n.t("cli.tui.misc.option_offline"), False),
        ("l", "toggle_log", i18n.t("cli.tui.common.bind_toggle_log"), False),
    )

    can_focus = True

    def __init__(self, source: MiscSource | None = None, *, id: str | None = None) -> None:
        super().__init__(id=id)
        self.source: MiscSource = source if source is not None else SubprocessMiscSource()
        self.last_error: str = ""
        self.last_result: str = ""
        self._busy = False
        self._confirm = compat.PendingConfirm()
        self._pending_project: str = ""
        self._output_lines: tuple[str, ...] = ()
        self._output_rendered: str = ""
        self._status_rendered: str = i18n.t("cli.tui.common.status_ready")
        self._init_status_log()

    _WORKSPACE_ID = "page-misc"
    _DEFAULT_LAYOUT: layout_tree.DockNode = layout_tree.DockLeaf("migrate")

    def compose(self) -> compat.ComposeResult:
        initial_tree = compat.load_page_layout(self, self._WORKSPACE_ID, self._DEFAULT_LAYOUT)
        with compat.DockWorkspace(
            self._WORKSPACE_ID,
            self._DEFAULT_LAYOUT,
            initial_tree=initial_tree,
            compact_min_width=64,
            compact_min_height=16,
            compact_hide_splitters=True,
            on_layout_changed=self._on_workspace_layout_changed,
            id="misc-body",
        ):
            with compat.DockPane(
                "migrate",
                i18n.t("cli.tui.dock.pane_misc_migrate"),
                min_width=24,
                min_height=10,
                show_header=False,
                id="pane-misc-migrate",
            ):
                yield compat.Static(i18n.t("cli.tui.misc.hint"), id="misc-hint", markup=False)
                with compat.Horizontal(id="migrate-options"):
                    for flag, label_key in MIGRATE_SWITCHES:
                        yield compat.Checkbox(i18n.t(label_key), id=_option_id(flag))
                yield compat.Static("", id="migrate-output", markup=False)
        with compat.Horizontal(id="actions"):
            yield compat.Button(
                compat.key_hint(i18n.t("cli.tui.misc.button_migrate"), "enter"), id="migrate", variant="primary"
            )
            yield compat.Button(compat.key_hint(i18n.t("cli.tui.misc.bind_dry_run"), "p"), id="dry-run")
        yield from self.compose_status_log(i18n.t("cli.tui.common.status_ready"))

    def _on_workspace_layout_changed(self, tree: layout_tree.DockNode) -> None:
        compat.save_page_layout(self, self._WORKSPACE_ID, tree, self._DEFAULT_LAYOUT)

    def on_mount(self) -> None:

        compat.set_text_selection(self, False)
        self._mount_status_log()
        self._sync_output()
        self._sync_actions()

    def activate(self) -> None:
        """该页面无需预取数据。"""

    def focus_primary(self) -> None:
        """聚焦按钮。"""
        compat.focus_first(self, "#migrate")

    def action_toggle_option(self, index: int) -> None:
        """按数字键 1–4 切换对应的迁移开关。"""
        if not 0 <= index < len(MIGRATE_SWITCHES):
            return
        flag = MIGRATE_SWITCHES[index][0]
        checkbox = self.query_one(f"#{_option_id(flag)}", compat.Checkbox)
        checkbox.value = not checkbox.value

    @property
    def status_text(self) -> str:
        """返回状态栏当前文本。"""
        return self._status_rendered

    @property
    def pending_project(self) -> str:
        """返回已输入、等待确认的项目路径。"""
        return self._pending_project

    @property
    def output_text(self) -> str:
        """返回输出区当前显示的文本。"""
        return self._output_rendered

    @property
    def selected_flags(self) -> tuple[str, ...]:
        """返回当前勾选的开关，顺序与界面一致。"""
        chosen: list[str] = []
        for flag, _ in MIGRATE_SWITCHES:
            widget = self._action_widget(f"#{_option_id(flag)}")
            if isinstance(widget, compat.Checkbox) and widget.value:
                chosen.append(flag)
        return tuple(chosen)

    def reset_pending(self) -> None:
        """重置待确认的迁移操作。切换页面时由 :meth:`TuiApp.show_page` 调用。"""
        self._confirm.reset()
        self._pending_project = ""
        self._sync_actions()

    def action_migrate(self) -> None:

        self.request_migrate()

    def action_dry_run(self) -> None:

        if self._busy:
            self._notify_busy()
            return
        if not self._pending_project:
            self._set_status(i18n.t("cli.tui.misc.dry_run_need_path"))
            return
        self._start_migration(self._pending_project, dry_run=True)

    def request_migrate(self) -> None:
        """请求迁移。未指定路径时先请求输入，再显示确认框。"""
        if self._busy:
            self._notify_busy()
            return
        # 防抖窗口内忽略重复请求，避免叠加确认框。
        if not self._confirm.accept(MIGRATE_REQUEST):
            return
        project = self._pending_project
        if project:
            self._open_choice(project)
            return
        compat.ask_text(
            self.app,
            title=i18n.t("cli.tui.misc.dialog_title"),
            hint=i18n.t("cli.tui.misc.dialog_hint"),
            placeholder=i18n.t("cli.tui.misc.dialog_placeholder"),
            confirm_label=i18n.t("cli.tui.misc.dialog_confirm"),
            cancel_label=i18n.t("cli.tui.misc.dialog_cancel"),
            callback=self.on_project_entered,
        )

    def on_project_entered(self, project: str | None) -> None:

        if not project:
            self._set_status(i18n.t("cli.tui.misc.cancelled"))
            return
        self._pending_project = project
        self._sync_actions()
        # 输入框与确认框均响应 Enter 键，记录提交时间戳以防止连续按键误触发确认。
        self._confirm.reset()
        self._confirm.accept(project)
        self._open_choice(project)

    def _open_choice(self, project: str) -> None:
        self._set_status(i18n.t("cli.tui.misc.confirm_migrate_pending", project=project))
        # 确认框必须列明即将传递给 CLI 的参数。
        chosen = self.selected_flags
        options = " ".join(chosen) if chosen else i18n.t("cli.tui.misc.choice_options_none")
        hint = "\n".join(
            (
                i18n.t("cli.tui.misc.choice_hint", project=project),
                i18n.t("cli.tui.misc.choice_options", options=options),
            )
        )
        # 默认聚焦仅用于预览的只读选项，避免连续按 Enter 键误触迁移执行。
        compat.ask_choice(
            self.app,
            title=i18n.t("cli.tui.misc.dialog_title"),
            hint=hint,
            options=(
                (CHOICE_DRY_RUN, i18n.t("cli.tui.misc.choice_dry_run")),
                (CHOICE_MIGRATE, i18n.t("cli.tui.misc.choice_migrate")),
            ),
            cancel_label=i18n.t("cli.tui.misc.dialog_cancel"),
            callback=self.on_migration_choice,
        )

    def on_migration_choice(self, choice: str | None) -> None:

        project = self._pending_project
        if not project or not choice:
            self.reset_pending()
            self._set_status(i18n.t("cli.tui.misc.cancelled"))
            return
        if choice == CHOICE_DRY_RUN:
            # 迁移预览仅作只读检查，直接启动以跳过防抖确认。
            self._start_migration(project, dry_run=True)
            return
        # 防抖检查用于避免提交路径后因连续按 Enter 键误触确认执行迁移。
        if not self._confirm.accept(project):
            self._set_status(i18n.t("cli.tui.misc.confirm_migrate_again", project=project))
            return
        self._start_migration(project, dry_run=False)

    def _notify_busy(self) -> None:
        compat.notify(
            self.app,
            i18n.t("cli.tui.common.busy_title"),
            severity="warning",
            title=i18n.t("cli.tui.misc.button_migrate"),
        )

    def _start_migration(self, project: str, *, dry_run: bool) -> None:
        self._busy = True
        self._sync_actions()
        label = i18n.t("cli.tui.misc.label_dry_run" if dry_run else "cli.tui.misc.label_migrate")
        key = "cli.tui.misc.calling_dry_run" if dry_run else "cli.tui.misc.calling"
        self._set_status(i18n.t(key, project=project))
        # 在操作开始时保存固定参数，避免后台任务执行期间读取变动中的表单状态。
        flags = self.selected_flags
        self.run_worker(
            self._migrate(project, label, dry_run=dry_run, flags=flags), group="misc-migrate", exclusive=True
        )

    async def _migrate(self, project: str, label: str, *, dry_run: bool, flags: tuple[str, ...]) -> None:
        try:
            result = await asyncio.to_thread(self.source.migrate_legacy, project, dry_run=dry_run, flags=flags)
        except Exception as error:  # noqa: BLE001 - 数据源异常转换为操作结果。
            result = OperationResult(
                False, i18n.t("cli.tui.common.failed_label", label=label), f"{type(error).__name__}: {error}"
            )
        if result.detail:
            self._append_log_block(result.detail, dedupe_last=True)
        self._render_output(result.detail)
        if result.ok:
            self.last_result = result.message
            detail = result.detail.splitlines()[-1] if result.detail else ""
            self._set_status(
                i18n.t("cli.tui.misc.status_detail", message=result.message, detail=detail)
                if detail
                else result.message
            )
            compat.notify(self.app, result.message, severity="information", title=label)
            if not dry_run:
                # 迁移成功后清除路径输入，避免后续操作复用已完成的目标。
                self.reset_pending()
        else:
            self.last_error = result.detail or result.message
            tail = result.detail.splitlines()[-1] if result.detail else i18n.t("cli.tui.common.no_output")
            self._set_status(i18n.t("cli.tui.misc.failed_detail", message=result.message, detail=tail))
            compat.notify(self.app, result.message, severity="error", title=label)
        self._busy = False
        self._sync_actions()

    def _sync_actions(self) -> None:
        self.query_one("#migrate", compat.Button).disabled = self._busy
        # 试运行沿用最近一次预览或迁移的源目录。若无可用源目录则禁用。
        self.query_one("#dry-run", compat.Button).disabled = self._busy or not self._pending_project

    def _sync_output(self) -> None:
        widget = self._action_widget("#migrate-output")
        if widget is None:
            return
        widget.display = bool(self._output_lines)
        text = "\n".join(self._fit_page_width(line) for line in self._output_lines)
        self._output_rendered = text
        widget.update(compat.plain_text(text))

    def _render_output(self, detail: str) -> None:
        lines = [line for line in detail.splitlines() if line.strip()]
        self._output_lines = tuple(lines[-OUTPUT_LINES:])
        self._sync_output()

    def _fit_page_width(self, text: str) -> str:
        try:
            width = compat.widget_cells(self)[0] - 2
        except Exception:  # noqa: BLE001 - 未挂载时按保守宽度排版。
            width = 78
        return compat.truncate_cells(text, max(width, 8))

    def _action_widget(self, selector: str) -> compat.Widget | None:
        try:
            return self.query_one(selector)
        except Exception:  # noqa: BLE001 - 未挂载时按无控件处理。
            return None

    def _set_status(self, text: str) -> None:
        self._status_rendered = text
        self.query_one("#status", compat.Static).update(compat.plain_text(self._fit_page_width(text)))
        self._append_log_line(text, dedupe_last=True)

    @compat.on(compat.Button.Pressed)
    def _on_button_pressed(self, event: compat.Button.Pressed) -> None:
        if event.button.id == "migrate":
            self.request_migrate()
        elif event.button.id == "dry-run":
            self.action_dry_run()

    async def wait_for_idle(self) -> None:
        """等待该页发起的后台任务结束，供自动化检查与脚本使用。"""
        await compat.wait_for_idle(self.app, lambda: self._busy)
