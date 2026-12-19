"""CLI 命令层的终端展示、JSON 输出与 Typer 参数辅助。"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated, Any, NoReturn

import typer
from rich.console import Console
from typer.core import TyperGroup

from akaribot.cli import i18n
from akaribot.cli.instance import Instance, InstanceNotFound, resolve_instance

# 重写方法的 ctx 参数类型，优先使用内置 typer._click.Context，缺失时回退至 click.Context。
try:
    from typer._click import Context as ClickContext
except ImportError:
    from click import Context as ClickContext


def _stream_is_tty(stream: Any) -> bool:
    isatty = getattr(stream, "isatty", None)
    return bool(callable(isatty) and isatty())


# 管道模式下禁用 Rich 默认的 80 列强制折行，交由界面或下游按实际宽度换行。
console = Console(soft_wrap=not _stream_is_tty(sys.stdout))
err_console = Console(stderr=True, soft_wrap=not _stream_is_tty(sys.stderr))

InstancePathOption = Annotated[
    Path | None,
    typer.Option(
        "--instance",
        "-I",
        help=i18n.t("cli.common.instance_option"),
    ),
]


class FlatCommandGroup(TyperGroup):
    """单命令子应用的分组，在位置参数之后仍解析选项，且 usage 中不出现 ``COMMAND``。"""

    allow_interspersed_args = True
    passthrough_extra_args = False

    def collect_usage_pieces(self, ctx: ClickContext) -> list[str]:
        """usage 中不追加子命令占位符。"""
        return super(TyperGroup, self).collect_usage_pieces(ctx)

    def parse_args(self, ctx: ClickContext, args: list[str]) -> list[str]:
        """将剩余命令行参数传递给唯一命令，未启用原样传递时按多余参数抛出异常。"""
        rest = super().parse_args(ctx, args)
        pending = list(getattr(ctx, "_protected_args", None) or ())
        if pending:
            if self.passthrough_extra_args:
                ctx.args = [*pending, *ctx.args]
            else:
                ctx.fail(i18n.t("cli.common.unexpected_extra_argument", args=" ".join(pending)))
            ctx._protected_args = []
        return rest


class PassthroughCommandGroup(FlatCommandGroup):
    """将未识别参数原样传递给 core 的单命令分组。"""

    passthrough_extra_args = True


def fail(message: str, *, code: int = 1) -> NoReturn:
    """打印错误提示并以指定退出码终止当前命令。

    :param message: 面向用户的错误说明。
    :param code: 进程退出码。
    """
    err_console.print(f"[bold red]{i18n.t('cli.common.error_label')}[/bold red] {message}")
    raise typer.Exit(code)


def warn(message: str) -> None:
    """向标准错误打印警告提示。"""
    err_console.print(f"[bold yellow]{i18n.t('cli.common.warning_label')}[/bold yellow] {message}")


def ok(message: str) -> None:
    """向标准输出打印成功项提示。"""
    console.print(f"[green]✓[/green] {message}")


def step(index: int, total: int, title: str) -> None:
    """输出流程的步骤标题。"""
    console.print(f"[bold cyan][{index}/{total}][/bold cyan] {title}")


def emit_json(payload: Any, *, stream: Any | None = None, flush: bool = False) -> None:
    """将 JSON 数据以单行纯文本输出至目标流，供界面与脚本解析。

    :param payload: 可序列化的 JSON 数据对象。
    :param stream: 目标输出流，省略时写入 ``sys.stdout``。
    :param flush: 写入后是否立即刷新缓冲区。
    """
    target = sys.stdout if stream is None else stream
    target.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
    if flush:
        target.flush()


def require_instance(path: Path | None = None, *, python_override: Path | None = None) -> Instance:
    """命令层入口，解析实例并在失败时输出错误提示并退出。

    :param path: 明确指定的实例根目录，省略时按环境变量与向上查找定位。
    :param python_override: 解释器覆盖路径。
    :return: 解析所得的实例对象。
    """
    try:
        instance = resolve_instance(path, python_override=python_override)
    except InstanceNotFound as exc:
        fail(str(exc))
    assert instance is not None
    return instance


def open_adapter_instance() -> Any:
    """定位适配器与诊断命令使用的实例对象，失败时输出提示并退出。"""
    from akaribot.cli.adapter_store import NOT_AN_INSTANCE_HINT, NotAnInstanceError, load_instance

    try:
        return load_instance()
    except NotAnInstanceError as error:
        typer.secho(i18n.t("cli.adapter.fail_prefix", message=str(error)), fg=typer.colors.RED, err=True)
        typer.secho(NOT_AN_INSTANCE_HINT, fg=typer.colors.YELLOW, err=True)
        raise typer.Exit(1) from None
