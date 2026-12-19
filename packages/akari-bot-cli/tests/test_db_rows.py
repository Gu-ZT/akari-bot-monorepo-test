"""``akaribot db rows`` 测试，验证筛选、搜索与排序参数原样传递给 core，并正确显示页码。

数据读取通过子进程执行 ``python -m akaribot.core.entrypoints.data`` 完成。
用例通过模拟实例离线验证传递的命令参数、单行 JSON 输出与失败退出码。
"""

import io
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

from rich.console import Console
from typer.testing import CliRunner

from akaribot.cli import i18n
from akaribot.cli.commands import db as db_command
from akaribot.testing import Tester, func_case


def _use_cli_locale() -> None:
    i18n.build_locale_snapshot(list(i18n.SUPPORTED_LOCALES), [i18n.locales_dir()], "akaribot-cli")
    i18n.connect_locale_snapshot("akaribot-cli")


# 仅响应 `run_core_capture` 的模拟对象，`payload` 为 core 返回的 JSON，`returncode` 为退出码。
class _FakeInstance:
    def __init__(self, payload: object, *, returncode: int = 0) -> None:
        self.payload = payload
        self.returncode = returncode
        self.calls: list[tuple[str, tuple[str, ...]]] = []
        self.root = Path("/tmp/fake-instance")

    def run_core_capture(self, entrypoint: str, *args: str, timeout: float | None = 120.0, **env: str):
        self.calls.append((entrypoint, tuple(args)))
        text = json.dumps(self.payload, ensure_ascii=False)
        return subprocess.CompletedProcess(list(args), self.returncode, text, "")


def _page(**overrides) -> dict[str, object]:
    payload: dict[str, object] = {
        "table": "module_status",
        "total": 587,
        "rows": [{"module_name": "wordle", "load": True}],
        "limit": 50,
        "offset": 100,
        "order_by": "module_name:asc",
        "filters": ["load=true"],
        "search": "wik",
    }
    payload.update(overrides)
    return payload


def _invoke(instance, argv: list[str]):
    buffer = io.StringIO()
    console = Console(file=buffer, width=200, force_terminal=False)
    with (
        patch.object(db_command, "require_instance", return_value=instance),
        patch.object(db_command, "console", console),
    ):
        result = CliRunner().invoke(db_command.app, argv)
    return result, buffer.getvalue()


def _test_rows_passes_query_to_core():
    instance = _FakeInstance(_page())
    result, text = _invoke(
        instance,
        [
            "rows",
            "module_status",
            "--limit",
            "50",
            "--offset",
            "100",
            "--filter",
            "load=true",
            "--search",
            "wik",
            "--order-by",
            "module_name:asc",
        ],
    )
    entrypoint, args = instance.calls[0]
    return (
        result.exit_code == 0
        and entrypoint == "data"
        and args
        == (
            "rows",
            "module_status",
            "--limit",
            "50",
            "--offset",
            "100",
            "--filter",
            "load=true",
            "--search",
            "wik",
            "--order-by",
            "module_name:asc",
            "--json",
        )
        and i18n.t("cli.db.rows.conditions", conditions="load=true、搜索 wik") in text
    )


def _test_rows_shows_page_numbers():
    instance = _FakeInstance(_page())
    _result, text = _invoke(instance, ["rows", "module_status", "--limit", "50", "--offset", "100"])
    title = i18n.t("cli.db.rows.table_title", table="module_status", total=587, count=1, page=3, pages=12, offset=100)
    return title in text and "wordle" in text


def _test_rows_json_is_single_line():
    instance = _FakeInstance(_page())
    result, _text = _invoke(instance, ["rows", "module_status", "--filter", "load=true", "--json"])
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    payload = json.loads(lines[-1])
    return len(lines) == 1 and payload["total"] == 587 and payload["filters"] == ["load=true"]


def _test_rows_without_conditions():
    # 未指定条件时不传递 --filter / --search / --order-by，使命令行保持最短。
    instance = _FakeInstance(_page(filters=[], search="", offset=0))
    _result, text = _invoke(instance, ["rows", "module_status"])
    _entrypoint, args = instance.calls[0]
    return (
        "--filter" not in args
        and "--search" not in args
        and "--order-by" not in args
        and i18n.t("cli.db.rows.conditions", conditions="x") not in text
    )


def _test_rows_core_error_is_reported():
    # core 将原因写入 stdout 的 JSON，退出码 2 表示输入参数错误。CLI 保持该退出码。
    instance = _FakeInstance({"error": "表 module_status 没有列 'nosuch'。"}, returncode=2)
    result, _text = _invoke(instance, ["rows", "module_status", "--filter", "nosuch=1"])
    return result.exit_code == 2 and "nosuch" in result.output


@func_case
async def test_db_rows(tester: Tester):
    """cli.db.rows 筛选、搜索、排序与分页展示测试"""
    _use_cli_locale()
    await tester.test(_test_rows_passes_query_to_core, "筛选条件、搜索与排序参数原样传递给 core")
    await tester.test(_test_rows_shows_page_numbers, "表格标题显示总条数与页码")
    await tester.test(_test_rows_json_is_single_line, "指定 --json 时输出单行 JSON 且包含条件字段")
    await tester.test(_test_rows_without_conditions, "未指定筛选条件时省略对应参数")
    await tester.test(_test_rows_core_error_is_reported, "core 返回输入参数错误时保持退出码 2")

    return tester
