"""运行测试。"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from akaribot.cli import i18n
from akaribot.cli.instance import CliError
from akaribot.cli.ui import InstancePathOption, PassthroughCommandGroup, fail, require_instance

app = typer.Typer(
    help=i18n.t("cli.test.help"),
    cls=PassthroughCommandGroup,
    invoke_without_command=True,
    no_args_is_help=False,
)

TESTING_MODULE = "akaribot.testing"
TESTING_DIST = "akari-bot-testing"


def _ensure_testing_installed(target) -> None:
    # init 默认仅安装 core、适配器与指定模块，akari-bot-testing 属于开发阶段依赖。
    # 缺少该依赖包时若直接返回子进程的 No module named 异常，难以明确需要安装的包，因此提前检查并输出提示。
    try:
        proc = target.run_python_capture("-c", f"import {TESTING_MODULE}", timeout=60.0)
    except CliError as exc:
        raise CliError(i18n.t("cli.test.probe_failed", error=exc)) from exc
    if proc.returncode != 0:
        raise CliError(i18n.t("cli.test.testing_missing", dist=TESTING_DIST))


@app.callback(context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def test(
    ctx: typer.Context,
    path: Annotated[Path | None, typer.Argument(help=i18n.t("cli.test.arg_path"))] = None,
    ci: Annotated[bool, typer.Option("--ci", help=i18n.t("cli.test.option_ci"))] = False,
    coverage: Annotated[bool, typer.Option("--coverage", help=i18n.t("cli.test.option_coverage"))] = False,
    case: Annotated[list[str] | None, typer.Option("--case", help=i18n.t("cli.test.option_case"))] = None,
    workers: Annotated[str | None, typer.Option("-j", "--workers", help=i18n.t("cli.test.option_workers"))] = None,
    instance: InstancePathOption = None,
) -> None:
    """在实例环境中运行测试。未知参数原样传递给 ``akaribot.testing``。"""
    target = require_instance(instance)
    try:
        _ensure_testing_installed(target)
    except CliError as exc:
        fail(str(exc))
    args: list[str] = []
    if path is not None:
        args.append(str(path))
    for name in case or []:
        args += ["--case", name]
    if workers is not None:
        args += ["--workers", workers]
    args += list(ctx.args)
    # 测试执行器在导入阶段即读取 CI 与 COVERAGE，仅通过 argv 传入会生效过晚，因此模式必须通过环境变量传递。
    # 同时在 argv 中保留对应选项，确保 2 个入口的行为一致。
    env: dict[str, str] = {}
    if ci:
        args.append("--ci")
        env["CI"] = "1"
    if coverage:
        args.append("--coverage")
        env["COVERAGE"] = "1"
    raise typer.Exit(target.run_module("akaribot.testing", *args, **env))
