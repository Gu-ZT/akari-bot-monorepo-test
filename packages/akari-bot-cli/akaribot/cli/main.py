"""CLI 入口，负责注册全部子命令。

命令实现位于 :mod:`akaribot.cli.commands` 下，各自导出一个 Typer 子应用，该模块负责统一注册。
实例操作一律通过 :class:`akaribot.cli.instance.Instance` 执行。
"""

from importlib import metadata
from pathlib import Path

import typer

from akaribot.cli import __version__, i18n
from akaribot.cli.commands import (
    adapter,
    config,
    db,
    docs,
    doctor,
    init,
    instance,
    logs,
    migrate,
    module,
    new,
    run,
    service,
    test,
    tui,
    venv,
    workspace,
)

DIST_NAME = "akari-bot-cli"
# 无子命令时的退出码。click 8.2 及以上版本将 no_args_is_help 实现为 NoArgsIsHelpError，表示参数不足。
# 此处沿用退出码 2，并将帮助文本保留在标准输出通道。
NO_COMMAND_EXIT_CODE = 2


def version_string() -> str:
    """返回 CLI 版本号。

    版本号以包 metadata 为唯一来源，``pyproject.toml`` 仅需维护一处。包内常量与 ``pyproject.toml``
    的一致性由 ``tools/lint_versions.py`` 的 V5 规则校验。

    用 Nuitka onefile 打包后，``.dist-info`` 可能未随产物保留，查询会抛出 PackageNotFoundError
    或发生其他读取异常。此时统一回退至包内常量，仍无法获取时返回 ``unknown``。

    :return: 版本号字符串。
    """
    try:
        return metadata.version(DIST_NAME)
    except Exception:  # noqa: BLE001 - 回退必须覆盖用 Nuitka 打包后的产物的全部 metadata 读取失败。
        return __version__ or "unknown"


def _version_callback(value: bool) -> None:
    # click 先解析参数再判定子命令。此处必须声明为 eager，否则 `akaribot --version` 会被 `Missing command.` 拦截。
    # `--help` 同为 eager，两者同时指定时按命令行先后顺序生效，均以退出码 0 退出。
    if value:
        typer.echo(version_string())
        raise typer.Exit()


app = typer.Typer(
    name="akaribot",
    help="AkariBot 实例管理工具。",
    # 禁用 click 的 no_args_is_help，避免 click 8.2 及以上版本通过异常面板输出帮助文本。
    # 无参数调用由下方回调直接输出帮助，确保输出通道与退出码可控。
    no_args_is_help=False,
    add_completion=False,
)

for sub in (
    init,
    run,
    service,
    test,
    module,
    config,
    db,
    instance,
    adapter,
    venv,
    workspace,
    doctor,
    docs,
    new,
    tui,
    logs,
    migrate,
):
    app.add_typer(sub.app, name=sub.__name__.rsplit(".", 1)[-1])


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version: bool = typer.Option(False, "--version", callback=_version_callback, is_eager=True, help="打印版本后退出"),
    lang: str | None = typer.Option(None, "--lang", help="界面语言，如 zh_cn / en_us"),
) -> None:
    """AkariBot 实例管理工具。"""
    i18n.set_locale(lang)
    if ctx.invoked_subcommand is not None:
        return
    # 在交互终端中无参数调用时直接进入界面，无可用实例时引导初始化。
    # 在管道、CI 或重定向等非终端环境中直接输出帮助文本，避免界面启动失败。
    if not _tui_available():
        typer.echo(ctx.get_help())
        raise typer.Exit(code=NO_COMMAND_EXIT_CODE)
    if _ensure_instance(lang) is None:
        raise typer.Exit(code=NO_COMMAND_EXIT_CODE)
    from akaribot.cli.commands.tui import run_interactive

    run_interactive()


def _tui_available() -> bool:
    from akaribot.cli.invocation import is_interactive_terminal

    # 界面需要读取按键并绘制全屏内容，在管道与重定向环境下不可用。
    return is_interactive_terminal()


def _ensure_instance(lang: str | None) -> Path | None:
    # 初始化直接复用 `akaribot init` 的命令实现与交互问答流程，避免重复提问。
    # 确认取消或初始化失败时返回 `None`。
    from akaribot.cli.instance import resolve_instance_root

    # 在实例目录之外时使用注册表中的默认实例，已记录默认实例时直接沿用。
    found = resolve_instance_root()
    if found is not None:
        return found
    from akaribot.cli.commands.init import init

    typer.confirm(i18n.t("cli.main.init_confirm", root=Path.cwd()), abort=True)
    init(Path.cwd(), locale=lang)
    found = resolve_instance_root()
    if found is None:
        typer.echo(i18n.t("cli.main.init_failed"), err=True)
    return found


if __name__ == "__main__":
    app()
