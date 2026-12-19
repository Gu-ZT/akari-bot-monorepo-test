"""``akaribot.cli.docs_engine.facts`` 的命令采集与失败回退测试。"""

from unittest.mock import patch

from akaribot.cli.docs_engine import facts
from akaribot.testing import Tester, func_case


async def _test_collects_known_commands():
    commands = facts.collect_cli_commands()
    return {"module add", "module remove", "docs build", "adapter instance add"} <= set(commands)


async def _test_nested_and_toggle_options():
    commands = facts.collect_cli_commands()
    venv_add = commands.get("venv add", {})
    names = {name for option in venv_add.get("options") or [] for name in option.get("names", [])}
    doctor = commands.get("doctor", {})
    return "--save" in names and "--no-save" in names and "COMMAND [ARGS]..." not in str(doctor.get("usage", ""))


async def _test_module_add_options():
    entry = facts.collect_cli_commands().get("module add", {})
    options = entry.get("options") or []
    names = {name for option in options for name in option.get("names", [])}
    return (
        "--dist" in names
        and "--save" not in names
        and "module add" in str(entry.get("usage", ""))
        and bool(options)
        and all(option.get("names") for option in options)
    )


async def _test_entry_shape():
    entry = facts.collect_cli_commands().get("module add", {})
    arguments = entry.get("arguments") or []
    options = entry.get("options") or []
    return (
        bool(entry.get("summary"))
        and any(argument.get("name") == "name" and argument.get("required") is False for argument in arguments)
        and all(isinstance(option.get("isFlag"), bool) for option in options)
        and any(option.get("isFlag") and option.get("default") == "false" for option in options)
    )


async def _test_failure_returns_empty():
    with patch("typer.main.get_command", side_effect=RuntimeError("boom")):
        return facts.collect_cli_commands() == {}


async def _test_cli_groups_structure():
    groups = facts.collect_cli_groups()
    overview = groups.get("*") or []
    docs_entries = groups.get("docs") or []
    overview_names = [entry.get("command") for entry in overview]
    docs_names = [entry.get("command") for entry in docs_entries]
    return (
        {"init", "run", "module", "docs", "tui"} <= set(overview_names)
        and all(entry.get("group") and entry.get("summary") for entry in overview)
        and {"docs list", "docs build", "docs dev"} <= set(docs_names)
        and all(entry.get("subcommand") for entry in docs_entries)
    )


async def _test_cli_and_tui_fact_datasets():
    datasets = facts.collect_cli_facts()
    expected = {"cli.env_vars", "cli.exit_codes", "tui.pages", "tui.global_bindings", "tui.key_syntax"}
    if set(datasets) != expected:
        return False
    valid_schema = all(
        isinstance(ds.get("columns"), list)
        and bool(ds["columns"])
        and isinstance(ds.get("rows"), list)
        and bool(ds["rows"])
        and isinstance(ds.get("labelKey"), str)
        and isinstance(ds.get("codeLabel"), bool)
        for ds in datasets.values()
    )
    env_names = {row["name"] for row in datasets["cli.env_vars"]["rows"]}
    exit_codes = {row["code"] for row in datasets["cli.exit_codes"]["rows"]}
    pages = datasets["tui.pages"]["rows"]
    bindings = {row["keys"] for row in datasets["tui.global_bindings"]["rows"]}
    return (
        valid_schema
        and {"AKARI_INSTANCE_DIR", "AKARIBOT_HOME", "AKARIBOT_DOCS_BASE", "AKARIBOT_TUI_GRAPHICS"} <= env_names
        and {"0", "1", "2"} <= exit_codes
        and len(pages) >= 12
        and all(row.get("group") and row.get("page") and row.get("description") for row in pages)
        and "q / Ctrl+Q" in bindings
        and len(datasets["tui.key_syntax"]["rows"]) >= 14
    )


@func_case
async def test_docs_facts(tester: Tester):
    """cli.docs_engine.facts 命令采集测试"""
    await tester.test(_test_collects_known_commands, "采集模块、文档与 3 级子命令")
    await tester.test(_test_nested_and_toggle_options, "布尔正反开关与单命令用法")
    await tester.test(_test_module_add_options, "module add 的选项、用法与名称")
    await tester.test(_test_entry_shape, "参数与选项字段结构")
    await tester.test(_test_failure_returns_empty, "采集失败时返回空映射")
    await tester.test(_test_cli_groups_structure, "按顶层分组整理命令导航与子命令清单")
    await tester.test(_test_cli_and_tui_fact_datasets, "采集 CLI 环境变量、退出码与 TUI 静态清单")
    return tester
