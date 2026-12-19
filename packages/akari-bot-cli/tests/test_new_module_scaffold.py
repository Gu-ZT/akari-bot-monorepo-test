"""``akaribot new module`` 脚手架渲染测试。

模板引用的上下文键必须与 ``prepare_commands`` 及 ``prepare_test_cases`` 生成的键一致，否则在渲染 README 与测试文件时会抛出 Jinja 未定义错误。

该文件验证 README 与测试文件的渲染结果，以及生成的模块定义省略 ``doc`` 参数并在存在 ``docs/index.md`` 时自动具备文档标记。
"""

import ast
import importlib.util
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from akaribot.cli import i18n
from akaribot.cli.commands.new import collect_plan, template_root, write_package
from akaribot.core.loader import ModulesManager
from akaribot.testing import Tester, func_case


def _build(target_root: Path, *, name: str = "greet") -> Path:
    plan = collect_plan(
        name=name,
        desc=None,
        author="tester",
        license=None,
        aliases=[],
        platforms=[],
        excluded_platforms=[],
        components=["command"],
        commands=[],
        has_config=False,
        has_database=False,
        has_assets=False,
        has_data_dir=False,
        with_tests=True,
        non_interactive=True,
    )
    target = target_root / f"akari-bot-module-{name}"
    write_package(plan, template_root(None), target, False)
    return target


def _load_scaffold_doc_flag(package_dir: Path, name: str) -> bool | None:
    module_dir = package_dir / "akaribot" / "modules" / name
    init_file = module_dir / "__init__.py"
    full_name = f"akaribot.modules.{name}"
    spec = importlib.util.spec_from_file_location(
        full_name,
        init_file,
        submodule_search_locations=[str(module_dir)],
    )
    assert spec is not None and spec.loader is not None
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = loaded
    try:
        spec.loader.exec_module(loaded)
        registered = ModulesManager.modules.get(name)
        return registered.doc if registered is not None else None
    finally:
        sys.modules.pop(full_name, None)
        if name in ModulesManager.modules:
            ModulesManager.remove_modules([name])
            ModulesManager.refresh_modules_aliases()


def _test_readme_documents_default_command():
    with TemporaryDirectory() as tmp:
        readme = (_build(Path(tmp)) / "README.md").read_text(encoding="utf-8")
    return "- `~greet`：执行 greet 的默认命令。" in readme


def _test_generated_test_file_calls_module_name():
    with TemporaryDirectory() as tmp:
        source = (_build(Path(tmp)) / "tests" / "test_greet.py").read_text(encoding="utf-8")
    return (
        '"""default 命令返回预期文案。"""' in source
        and '"~greet",' in source
        and "from akaribot.testing import HasI18N, Tester, func_case" in source
        and 'HasI18N("greet.message.hello")' in source
    )


def _test_generated_module_omits_doc_param():
    with TemporaryDirectory() as tmp:
        source = (_build(Path(tmp)) / "akaribot" / "modules" / "greet" / "__init__.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "module"
    ]
    return len(calls) == 1 and all(keyword.arg != "doc" for keyword in calls[0].keywords) and "doc=" not in source


def _test_scaffold_module_auto_detects_docs():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        no_doc_pkg = _build(root, name="scaffold_nodoc")
        with_doc_pkg = _build(root, name="scaffold_withdoc")
        docs_dir = with_doc_pkg / "akaribot" / "modules" / "scaffold_withdoc" / "docs"
        docs_dir.mkdir(parents=True)
        (docs_dir / "index.md").write_text("# scaffold_withdoc\n", encoding="utf-8")
        without_docs = _load_scaffold_doc_flag(no_doc_pkg, "scaffold_nodoc")
        with_docs = _load_scaffold_doc_flag(with_doc_pkg, "scaffold_withdoc")
    return without_docs is False and with_docs is True


def _use_cli_locale() -> None:
    i18n.build_locale_snapshot(list(i18n.SUPPORTED_LOCALES), [i18n.locales_dir()], "akaribot-cli")
    i18n.connect_locale_snapshot("akaribot-cli")


@func_case
async def test_new_module_scaffold(tester: Tester):
    """new module 脚手架渲染测试"""
    _use_cli_locale()
    await tester.test(_test_readme_documents_default_command, "README 列出默认命令")
    await tester.test(
        _test_generated_test_file_calls_module_name, "生成的测试文件以模块名称调用默认命令并使用 HasI18N 验证回复"
    )
    await tester.test(_test_generated_module_omits_doc_param, "生成的模块定义省略 doc 参数")
    await tester.test(_test_scaffold_module_auto_detects_docs, "脚手架模块按 docs/index.md 自动标记文档状态")
    return tester
