"""启动交互界面，提供 ``--self-check`` 诊断与 ``--headless`` 无终端检查入口。"""

from __future__ import annotations

from pathlib import Path

import typer

from akaribot.cli import i18n

app = typer.Typer(
    help=i18n.t("cli.tui_cmd.help"),
    no_args_is_help=False,
)


@app.callback(invoke_without_command=True)
def tui(
    self_check: bool = typer.Option(False, "--self-check", help=i18n.t("cli.tui_cmd.option_self_check")),
    headless: bool = typer.Option(False, "--headless", help=i18n.t("cli.tui_cmd.option_headless")),
    no_mouse: bool = typer.Option(False, "--no-mouse", help=i18n.t("cli.tui_cmd.option_no_mouse")),
) -> None:
    """启动 AkariBot 交互界面。"""
    if self_check:
        from akaribot.cli.tui.selfcheck import run_self_check

        raise typer.Exit(code=run_self_check())
    if headless:
        from akaribot.cli.tui.selfcheck import run_headless

        raise typer.Exit(code=run_headless(mouse=not no_mouse))
    run_interactive(mouse=not no_mouse)


def run_interactive(*, mouse: bool = True) -> None:
    """在当前终端启动交互界面，退出后打印耗时摘要。

    :param mouse: 是否请求鼠标追踪。
    """
    from akaribot.cli import invocation

    if not invocation.is_interactive_terminal():
        typer.echo(i18n.t("cli.tui_cmd.not_terminal"), err=True)
        raise typer.Exit(code=2)

    # 延迟导入界面模块，避免常规命令承担界面初始化开销。
    from akaribot.cli.tui.app import run_tui

    result = run_tui(mouse=mouse, boot_note=register_active())
    typer.echo(result.summary(), err=True)
    raise typer.Exit(code=result.exit_code)


def register_active() -> str:
    """记录当前目录对应的实例，或发现并切换到唯一的下级实例。

    :return: 提示文案，无操作时返回空串。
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
