"""akaribot.core.component 组件注册系统单元测试。"""

import ast
import inspect
import sys
import tempfile
import types
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from akaribot.core.component import module
from akaribot.core.loader import ModulesManager
from akaribot.core.registry import PackageEntry, PackageManifest, PackageRegistry, has_package_docs
from akaribot.core.types import Module
from akaribot.testing import Tester, func_case


@contextmanager
def _isolated_registry(entries: dict[str, PackageEntry]):
    original_entries = PackageRegistry._entries
    original_index = PackageRegistry._by_import_path
    original_discovered = PackageRegistry._discovered
    try:
        PackageRegistry._entries = dict(entries)
        PackageRegistry._by_import_path = {entry.import_path: entry for entry in entries.values()}
        PackageRegistry._discovered = True
        yield
    finally:
        PackageRegistry._entries = original_entries
        PackageRegistry._by_import_path = original_index
        PackageRegistry._discovered = original_discovered


def _capture_module_call(namespace: dict, code: str) -> Module:
    captured: list[Module] = []

    def _record(mod: Module, _py_module_name: str):
        captured.append(mod)

    with patch.object(ModulesManager, "add_module", side_effect=_record):
        exec(compile(code, namespace.get("__file__", "<memory>"), "exec"), namespace)
    if len(captured) != 1:
        raise AssertionError(f"Expected 1 captured module, got {len(captured)}")
    return captured[0]


def _test_module_assign_basic():
    try:
        m = Module.assign(module_name="test_mod", alias=None, recommend_modules=None, developers=None)
        return m.module_name == "test_mod" and m.base is False and m.load is True
    except Exception:
        return False


def _test_module_assign_alias_str():
    try:
        m = Module.assign(module_name="test_mod", alias="tm", recommend_modules=None, developers=None)
        return m.alias == {"tm": "test_mod"}
    except Exception:
        return False


def _test_module_assign_alias_list():
    try:
        m = Module.assign(module_name="test_mod", alias=["t1", "t2"], recommend_modules=None, developers=None)
        return m.alias == {"t1": "test_mod", "t2": "test_mod"}
    except Exception:
        return False


def _test_module_assign_available_for():
    try:
        m = Module.assign(
            module_name="test_mod", alias=None, recommend_modules=None, developers=None, available_for="QQ"
        )
        return m.available_for == ["QQ"]
    except Exception:
        return False


def _test_module_to_dict():
    try:
        m = Module.assign(
            module_name="test_mod", alias=None, recommend_modules=None, developers=None, desc="Test module"
        )
        d = m.to_dict()
        return d["module_name"] == "test_mod" and d["desc"] == "Test module" and "commands" in d and "regexp" in d
    except Exception:
        return False


def _test_module_bot_permission_requirements():
    try:
        m = Module.assign(
            module_name="test_mod",
            alias=None,
            recommend_modules=None,
            developers=None,
            event=True,
            rss=True,
            required_bot_permissions="can_manage_members",
        )
        return (
            m.required_bot_permissions == ["can_manage_members"]
            and m.bot_permissions_for_enable()
            == ["can_manage_members", "can_read_all_messages", "can_send_proactive_messages"]
            and m.to_dict()["required_bot_permissions"] == ["can_manage_members"]
        )
    except Exception:
        return False


def _test_module_signature_removes_doc_param():
    if "doc" in inspect.signature(module).parameters:
        return False
    try:
        module("tmp_doc_param_rejected", doc=True)
    except TypeError:
        return True
    return False


def _test_module_auto_detects_registered_packages():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        single_root = root / "single_demo"
        (single_root / "docs").mkdir(parents=True)
        (single_root / "docs" / "index.md").write_text("# Single\n", encoding="utf-8")

        multi_root = root / "multi_demo"
        (multi_root / "docs").mkdir(parents=True)
        (multi_root / "docs" / "index.md").write_text("# Multi\n", encoding="utf-8")

        nodoc_root = root / "nodoc_demo"
        nodoc_root.mkdir(parents=True)

        entries = {
            "module:single_demo": PackageEntry(
                kind="module",
                name="single_demo",
                dist_name="",
                version="0+local",
                import_path="akaribot.modules.single_demo",
                root=single_root,
                manifest=PackageManifest(),
            ),
            "module:multi_demo": PackageEntry(
                kind="module",
                name="multi_demo",
                dist_name="",
                version="0+local",
                import_path="akaribot.modules.multi_demo",
                root=multi_root,
                manifest=PackageManifest(),
            ),
            "module:nodoc_demo": PackageEntry(
                kind="module",
                name="nodoc_demo",
                dist_name="",
                version="0+local",
                import_path="akaribot.modules.nodoc_demo",
                root=nodoc_root,
                manifest=PackageManifest(),
            ),
        }
        with _isolated_registry(entries):
            single_mod = _capture_module_call(
                {"__name__": "akaribot.modules.single_demo", "module": module},
                'module("single_demo")',
            )
            multi_mod = _capture_module_call(
                {"__name__": "akaribot.modules.multi_demo.sub.leaf", "module": module},
                'module("multi_leaf")',
            )
            nodoc_mod = _capture_module_call(
                {"__name__": "akaribot.modules.nodoc_demo", "module": module},
                'module("nodoc_demo")',
            )

    PackageRegistry.discover(force=True)
    builtin_entry = PackageRegistry.by_import_path("akaribot.modules.core.common_tools.help")
    builtin_mod = _capture_module_call(
        {"__name__": "akaribot.modules.core.common_tools.demo_probe", "module": module},
        'module("builtin_probe")',
    )
    return (
        single_mod.doc is True
        and multi_mod.doc is True
        and nodoc_mod.doc is False
        and builtin_entry is not None
        and has_package_docs(builtin_entry.root) is True
        and builtin_mod.doc is True
    )


def _test_module_auto_detects_temp_package_docs():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with_docs = root / "ns_root" / "pkg_with_docs"
        (with_docs / "docs").mkdir(parents=True)
        (with_docs / "docs" / "index.md").write_text("# Docs\n", encoding="utf-8")
        (with_docs / "sub").mkdir(parents=True)
        pkg_init = with_docs / "__init__.py"
        sub_init = with_docs / "sub" / "__init__.py"
        sub_leaf = with_docs / "sub" / "leaf.py"
        pkg_init.write_text("", encoding="utf-8")
        sub_init.write_text("", encoding="utf-8")
        sub_leaf.write_text("", encoding="utf-8")

        without_docs = root / "pkg_without_docs"
        without_docs.mkdir(parents=True)
        nodoc_init = without_docs / "__init__.py"
        nodoc_init.write_text("", encoding="utf-8")

        script_dir_with_docs = root / "standalone_with_docs"
        (script_dir_with_docs / "docs").mkdir(parents=True)
        (script_dir_with_docs / "docs" / "index.md").write_text("# Script\n", encoding="utf-8")
        script_with_docs = script_dir_with_docs / "entry.py"
        script_with_docs.write_text("", encoding="utf-8")

        script_dir_without_docs = root / "standalone_without_docs"
        script_dir_without_docs.mkdir(parents=True)
        script_without_docs = script_dir_without_docs / "entry.py"
        script_without_docs.write_text("", encoding="utf-8")

        ns_mod = types.ModuleType("_akari_tmp_ns")
        ns_mod.__path__ = [str(root / "ns_root")]
        real_pkg_mod = types.ModuleType("_akari_tmp_ns.pkg_with_docs")
        real_pkg_mod.__file__ = str(pkg_init)
        sub_pkg_mod = types.ModuleType("_akari_tmp_ns.pkg_with_docs.sub")
        sub_pkg_mod.__file__ = str(sub_init)
        nodoc_pkg_mod = types.ModuleType("_akari_tmp_nodoc")
        nodoc_pkg_mod.__file__ = str(nodoc_init)

        injected = {
            "_akari_tmp_ns": ns_mod,
            "_akari_tmp_ns.pkg_with_docs": real_pkg_mod,
            "_akari_tmp_ns.pkg_with_docs.sub": sub_pkg_mod,
            "_akari_tmp_nodoc": nodoc_pkg_mod,
        }
        try:
            sys.modules.update(injected)
            nested_mod = _capture_module_call(
                {
                    "__name__": "_akari_tmp_ns.pkg_with_docs.sub.leaf",
                    "__package__": "_akari_tmp_ns.pkg_with_docs.sub",
                    "__file__": str(sub_leaf),
                    "module": module,
                },
                'module("tmp_nested")',
            )
            nodoc_mod = _capture_module_call(
                {
                    "__name__": "_akari_tmp_nodoc",
                    "__package__": "_akari_tmp_nodoc",
                    "__file__": str(nodoc_init),
                    "module": module,
                },
                'module("tmp_nodoc")',
            )
            standalone_ok = _capture_module_call(
                {
                    "__name__": "_akari_tmp_script_ok",
                    "__package__": "",
                    "__file__": str(script_with_docs),
                    "module": module,
                },
                'module("tmp_script_ok")',
            )
            standalone_none = _capture_module_call(
                {
                    "__name__": "_akari_tmp_script_none",
                    "__package__": "",
                    "__file__": str(script_without_docs),
                    "module": module,
                },
                'module("tmp_script_none")',
            )
        finally:
            for key in injected:
                sys.modules.pop(key, None)

    return (
        nested_mod.doc is True and nodoc_mod.doc is False and standalone_ok.doc is True and standalone_none.doc is False
    )


def _test_module_auto_detects_in_memory_module():
    mem_mod = _capture_module_call({"__name__": "_akari_in_memory_demo", "module": module}, 'module("in_memory_demo")')
    return mem_mod.doc is False


def _test_repo_modules_omit_doc_kwarg():
    roots = [Path(__file__).resolve().parents[1] / "akaribot" / "modules"]
    repo_modules = Path(__file__).resolve().parents[3] / "packages" / "modules"
    if repo_modules.is_dir():
        roots.append(repo_modules)

    offenders: list[str] = []
    for base in roots:
        for path in sorted(base.rglob("*.py")):
            if "tests" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                is_module_call = (isinstance(node.func, ast.Name) and node.func.id == "module") or (
                    isinstance(node.func, ast.Attribute) and node.func.attr == "module"
                )
                if not is_module_call:
                    continue
                if any(kw.arg == "doc" for kw in node.keywords):
                    offenders.append(f"{path}:{node.lineno}")
    return len(offenders) == 0


@func_case
async def test_component(tester: Tester):
    """akaribot.core.component 组件注册系统测试"""
    await tester.test(_test_module_assign_basic, "Module.assign 基本创建测试")
    await tester.test(_test_module_assign_alias_str, "Module.assign 字符串别名测试")
    await tester.test(_test_module_assign_alias_list, "Module.assign 列表别名测试")
    await tester.test(_test_module_assign_available_for, "Module.assign available_for 测试")
    await tester.test(_test_module_to_dict, "Module.to_dict 测试")
    await tester.test(_test_module_bot_permission_requirements, "Module 机器人权限需求测试")
    await tester.test(_test_module_signature_removes_doc_param, "module() 签名移除 doc 参数测试")
    await tester.test(_test_module_auto_detects_registered_packages, "已注册包自动检测 docs/index.md 测试")
    await tester.test(_test_module_auto_detects_temp_package_docs, "临时包与独立脚本自动检测 docs/index.md 测试")
    await tester.test(_test_module_auto_detects_in_memory_module, "内存模块无 __file__ 时 doc 为 False 测试")
    await tester.test(_test_repo_modules_omit_doc_kwarg, "仓库模块调用 module() 无残留 doc 参数测试")
    return tester
