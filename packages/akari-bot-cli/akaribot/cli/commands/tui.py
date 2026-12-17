"""启动交互界面，提供 ``--self-check`` 诊断与 ``--headless`` 无界面检查入口。"""

from __future__ import annotations

from pathlib import Path

import typer

from akaribot.cli import i18n
from akaribot.cli.tui_prefs import MASCOT_PLACEMENT_MODES, MASCOT_RENDER_MODES

app = typer.Typer(
    help=i18n.t("cli.tui_cmd.help"),
    no_args_is_help=False,
)


@app.callback(invoke_without_command=True)
def tui(
    self_check: bool = typer.Option(False, "--self-check", help=i18n.t("cli.tui_cmd.option_self_check")),
    headless: bool = typer.Option(False, "--headless", help=i18n.t("cli.tui_cmd.option_headless")),
    no_mouse: bool = typer.Option(False, "--no-mouse", help=i18n.t("cli.tui_cmd.option_no_mouse")),
    mascot: bool | None = typer.Option(None, "--mascot/--no-mascot", help=i18n.t("cli.tui_cmd.option_mascot")),
    mascot_size: int | None = typer.Option(
        None, "--mascot-size", min=25, max=100, help=i18n.t("cli.tui_cmd.option_mascot_size")
    ),
    mascot_render: str | None = typer.Option(None, "--mascot-render", help=i18n.t("cli.tui_cmd.option_mascot_render")),
    mascot_placement: str | None = typer.Option(
        None, "--mascot-placement", help=i18n.t("cli.tui_cmd.option_mascot_placement")
    ),
) -> None:
    """启动 AkariBot 交互界面。"""
    if mascot_render is not None:
        normalized_render = mascot_render.strip().lower()
        if normalized_render not in MASCOT_RENDER_MODES:
            raise typer.BadParameter(
                i18n.t("cli.tui_cmd.invalid_mascot_render", value=mascot_render),
                param_hint="--mascot-render",
            )
        mascot_render = normalized_render
    if mascot_placement is not None:
        normalized_placement = mascot_placement.strip().lower()
        if normalized_placement not in (*MASCOT_PLACEMENT_MODES, "pet"):
            raise typer.BadParameter(
                i18n.t("cli.tui_cmd.invalid_mascot_placement", value=mascot_placement),
                param_hint="--mascot-placement",
            )
        mascot_placement = normalized_placement
    if self_check:
        from akaribot.cli.tui.selfcheck import run_self_check

        raise typer.Exit(code=run_self_check())
    if headless:
        from akaribot.cli.tui.selfcheck import run_headless

        raise typer.Exit(code=run_headless(mouse=not no_mouse))
    run_interactive(
        mouse=not no_mouse,
        mascot_enabled=mascot,
        mascot_size=mascot_size,
        mascot_render=mascot_render,
        mascot_placement=mascot_placement,
    )


def run_interactive(
    *,
    mouse: bool = True,
    mascot_enabled: bool | None = None,
    mascot_size: int | None = None,
    mascot_render: str | None = None,
    mascot_placement: str | None = None,
) -> None:
    """在当前终端启动交互界面，退出后输出耗时摘要。

    :param mouse: 是否请求鼠标追踪。
    :param mascot_enabled: 本次会话是否启用角色装饰，为 ``None`` 时读取本机偏好。
    :param mascot_size: 角色装饰的初始像素分辨率，指定时覆盖本次会话的偏好设置。
    :param mascot_render: 本次会话的角色装饰渲染模式（``auto``、``image``、``block`` 或 ``half``），为 ``None`` 时读取本机偏好。
    :param mascot_placement: 本次会话的角色显示位置模式（``shell``、``page``、``floating`` 或 ``pet``），为 ``None`` 时读取本机偏好。
    """
    from akaribot.cli import invocation

    if not invocation.is_interactive_terminal():
        typer.echo(i18n.t("cli.tui_cmd.not_terminal"), err=True)
        raise typer.Exit(code=2)

    # 延迟导入界面模块，避免常规命令承担界面初始化开销。
    from akaribot.cli.tui import _compat as compat
    from akaribot.cli.tui.app import run_tui
    from akaribot.cli.tui_prefs import crash_log_path

    try:
        result = run_tui(
            mouse=mouse,
            boot_note=register_active(),
            mascot_enabled=mascot_enabled,
            mascot_size=mascot_size,
            mascot_render=mascot_render,
            mascot_placement=mascot_placement,
        )
    except Exception as error:  # noqa: BLE001 - 界面启动与初始化异常均输出完整 traceback 并写入崩溃日志。
        report = compat.format_fatal_report([(error, compat.format_exception_traceback(error))])
        written = compat.write_crash_log(report, crash_log_path())
        header = (
            i18n.t("cli.tui.app.fatal_crash_logged", path=str(written))
            if written is not None
            else i18n.t("cli.tui.app.fatal_crash")
        )
        compat.emit_fatal_stderr(header, report)
        raise typer.Exit(code=1) from None
    typer.echo(result.summary(), err=True)
    raise typer.Exit(code=result.exit_code)


def register_active() -> str:
    """记录当前目录对应的实例，或发现并切换到唯一的下级实例。

    :return: 提示文案，无操作时返回空字符串。
    """
    from akaribot.cli.instance import resolve_instance_root
    from akaribot.cli.instances import InstanceRegistry, child_instances, register_existing
    from akaribot.cli.tui import context

    root = resolve_instance_root()
    adopted = False
    if root is None:
        found = child_instances(Path.cwd(), limit=None)
        if len(found) > 1:
            listing = i18n.t("cli.common.list_separator").join(str(path) for path in found)
            return i18n.t("cli.tui_cmd.discover_ambiguous", count=len(found), found=listing)
        if not found:
            return ""
        root = found[0]
        adopted = True
    # 记录失败不阻止界面启动，错误由通知呈现。
    try:
        entry = register_existing(root)
    except Exception as error:  # noqa: BLE001
        return i18n.t("cli.tui_cmd.register_auto_failed", error=f"{type(error).__name__}: {error}")
    if adopted:
        context.set_active_root(root)
        # register_existing 仅返回新增记录，已有实例的名称需要从注册表读取。
        known = entry if entry is not None else InstanceRegistry().find_by_root(root)
        name = known.name if known is not None else str(root)
        return i18n.t("cli.tui_cmd.discover_done", name=name, root=root, parent=Path.cwd())
    if entry is None:
        return ""
    return i18n.t("cli.tui.dashboard.register_auto", name=entry.name, root=entry.root)
