""".agents/scripts/lint_boundaries.py 的 B8 与 B13 分层检查测试。"""

import importlib.util
import sys
from pathlib import Path

from akaribot.testing import Tester, func_case

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL_PATH = REPO_ROOT / ".agents" / "scripts" / "lint_boundaries.py"


def _tool():
    spec = importlib.util.spec_from_file_location("lint_boundaries_under_test", TOOL_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _cli_location(tool, subpath: str):
    relative = f"{tool.CLI_SOURCE_PREFIX}{subpath}"
    package = ".".join(relative.split("/")[2:-1])
    return tool.Location(
        relative=relative,
        layer="cli",
        owner=None,
        package=package,
        dist_relative="packages/akari-bot-cli",
        official=False,
    )


def _test_b13_allows_compat_file_and_package_ui_imports() -> bool:
    tool = _tool()
    workspace = tool.Workspace(dists=(), owner_to_dists={}, core_api_names=frozenset())
    allowed_paths = ("tui/_compat.py", "tui/_compat/__init__.py", "tui/_compat/dock.py")
    targets = (
        ("textual.app.App", "App"),
        ("rich.text.Text", "Text"),
        ("typer.Exit", "Exit"),
    )
    for subpath in allowed_paths:
        location = _cli_location(tool, subpath)
        for target, symbol in targets:
            if tool.check_import(location, tool.ImportRef(1, target, symbol), workspace):
                return False
    return True


def _test_b13_rejects_compat_core_imports() -> bool:
    tool = _tool()
    workspace = tool.Workspace(dists=(), owner_to_dists={}, core_api_names=frozenset())
    for subpath in ("tui/_compat.py", "tui/_compat/dock.py"):
        location = _cli_location(tool, subpath)
        violations = tool.check_import(location, tool.ImportRef(1, "akaribot.core.api.Info", "Info"), workspace)
        if not (len(violations) == 1 and violations[0].rule == "B13" and violations[0].level == tool.LEVEL_ERROR):
            return False
    return True


def _test_b13_rejects_other_tui_modules_ui_and_core_imports() -> bool:
    tool = _tool()
    workspace = tool.Workspace(dists=(), owner_to_dists={}, core_api_names=frozenset())
    cases = (
        ("tui/dashboard.py", "textual.widgets.Static", "Static"),
        ("tui/dashboard.py", "rich.console.Console", "Console"),
        ("tui/dashboard.py", "typer.Option", "Option"),
        ("tui/dashboard.py", "akaribot.core.paths.Paths", "Paths"),
        ("tui/_compat_extra.py", "textual.app.App", "App"),
    )
    for subpath, target, symbol in cases:
        location = _cli_location(tool, subpath)
        violations = tool.check_import(location, tool.ImportRef(1, target, symbol), workspace)
        if not (len(violations) == 1 and violations[0].rule == "B13" and violations[0].level == tool.LEVEL_ERROR):
            return False
    return True


def _test_b8_checks_adapters_and_allows_public_api() -> bool:
    tool = _tool()
    workspace = tool.Workspace(dists=(), owner_to_dists={}, core_api_names=frozenset({"Info", "Features"}))
    location = tool.Location(
        relative="packages/adapters/akari-bot-adapter-demo/akaribot/adapters/demo/client.py",
        layer=tool.LAYER_ADAPTERS,
        owner="demo",
        package="akaribot.adapters.demo",
        dist_relative="packages/adapters/akari-bot-adapter-demo",
        official=False,
    )
    deep_unlisted = tool.check_import(
        location, tool.ImportRef(10, "akaribot.core.internal._helper", "_helper"), workspace
    )
    public_core = tool.check_import(location, tool.ImportRef(11, "akaribot.core.api.Info", "Info"), workspace)
    public_adapter = tool.check_import(
        location, tool.ImportRef(12, "akaribot.core.api.adapters.Features", "Features"), workspace
    )
    module_import = tool.check_import(location, tool.ImportRef(13, "akaribot.modules.coin.bot", "bot"), workspace)
    return (
        len(deep_unlisted) == 1
        and deep_unlisted[0].rule == "B8"
        and deep_unlisted[0].level == tool.LEVEL_WARN
        and not public_core
        and not public_adapter
        and len(module_import) == 1
        and module_import[0].rule == "B5"
        and module_import[0].level == tool.LEVEL_ERROR
    )


@func_case
async def test_lint_boundaries(tester: Tester):
    """lint_boundaries 分层边界规则测试。"""
    await tester.test(
        _test_b13_allows_compat_file_and_package_ui_imports, "B13 允许 _compat.py 与 _compat/ 导入界面依赖"
    )
    await tester.test(_test_b13_rejects_compat_core_imports, "B13 禁止 _compat.py 与 _compat/ 导入 akaribot.core")
    await tester.test(
        _test_b13_rejects_other_tui_modules_ui_and_core_imports, "B13 禁止其余 TUI 模块导入界面依赖与 akaribot.core"
    )
    await tester.test(_test_b8_checks_adapters_and_allows_public_api, "B8 检查适配器深路径导入并放行公开接口")
    return tester
