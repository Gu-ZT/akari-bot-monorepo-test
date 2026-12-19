"""``akaribot.cli.docs_engine.catalog`` 的清单解析、去重、CLI 本机合并与 registry 回退测试。"""

import json
from importlib import metadata
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from akaribot.cli import __version__ as cli_version
from akaribot.cli.docs_engine import catalog as docs_catalog
from akaribot.cli.docs_engine.model import DocsError
from akaribot.testing import Tester, func_case


class _FakeInstance:
    def __init__(self, root: Path, responses: dict[str, object]) -> None:
        self.root = Path(root)
        self.responses = responses
        self.calls: list[tuple[str, ...]] = []

    def run_core_capture(self, entrypoint: str, *args: str, timeout: float | None = None, **env: str):
        self.calls.append((entrypoint, *args))
        value = self.responses.get(entrypoint)
        if isinstance(value, BaseException):
            raise value
        return value


def _proc(payload: object = None, *, returncode: int = 0, stderr: str = "") -> SimpleNamespace:
    stdout = "" if payload is None else json.dumps(payload, ensure_ascii=False)
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


def _page(path: str, title: str, order: int, submenu: str = "") -> dict[str, object]:
    return {"path": path, "title": title, "order": order, "submenu": submenu}


def _docs_payload(root: Path) -> dict[str, object]:
    return {
        "schema": 1,
        "packages": [
            {
                "key": "wiki",
                "group": "module",
                "dist": "akari-bot-module-wiki",
                "name": "wiki",
                "version": "1.2.0",
                "title": "Wiki 查询",
                "summary": "查询 MediaWiki",
                "category": "知识查询",
                "category_order": 20,
                "doc_path": str(root / "docs" / "wiki"),
                "pixel_runtime": str(root / "pixel_runtime.zip"),
                "pixel_worker": str(root / "pyodide-worker.js"),
                "pages": [
                    _page("guide/setup.md", "安装", 20, submenu="钩子"),
                    _page("development.md", "安装与开发", 5),
                    _page("index.md", "概览", 0),
                ],
                "editable": True,
            },
            {
                "key": "wiki",
                "group": "module",
                "dist": "akari-bot-module-wiki",
                "name": "wiki",
                "version": "9.9.9",
                "title": "重复条目",
                "summary": "",
                "doc_path": str(root / "docs" / "wiki"),
                "pages": [],
            },
        ],
        "warnings": ["module-coin: 源码已声明 akaribot.docs 入口，但可编辑安装的元数据未记录"],
    }


def _local_doc_dir(base: Path) -> Path:
    directory = base / "cli-docs"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "index.md").write_text("# 概览\n", encoding="utf-8")
    (directory / "commands.md").write_text("# 命令\n", encoding="utf-8")
    return directory


def _local_version() -> str:
    try:
        return metadata.version(docs_catalog.CLI_DIST)
    except Exception:  # noqa: BLE001 - 与实现一致，打包环境下不存在 metadata。
        return cli_version


async def _test_parse_docs_payload():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        instance = _FakeInstance(root, {"docs": _proc(_docs_payload(root))})
        catalog = docs_catalog.load_catalog(instance, include_cli=False)
        first = catalog.packages[0]
        keys = catalog.keys()
        pages = [(page.path, page.title) for page in first.pages]
        calls = instance.calls
    return (
        keys == ("wiki",)
        and first.title == "Wiki 查询"
        and first.category == "知识查询"
        and first.category_order == 20
        and first.version == "1.2.0"
        and first.editable
        and first.pixel_runtime == str(root / "pixel_runtime.zip")
        and first.pixel_worker == str(root / "pyodide-worker.js")
        and pages == [("index.md", "概览"), ("guide/setup.md", "安装"), ("development.md", "安装与开发")]
        and first.pages[1].submenu == "钩子"
        and calls == [("docs", "list", "--json")]
        and catalog.warnings == ("module-coin: 源码已声明 akaribot.docs 入口，但可编辑安装的元数据未记录",)
    )


async def _test_select_filters_and_rejects_unknown():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        instance = _FakeInstance(root, {"docs": _proc(_docs_payload(root))})
        catalog = docs_catalog.load_catalog(instance, include_cli=False)
        selected = catalog.select(["wiki"])
        try:
            catalog.select(["missing"])
        except DocsError as exc:
            error = (str(exc), exc.key, exc.params.get("key"))
        else:
            error = ("", "", "")
    return (
        selected.keys() == ("wiki",)
        and error == ("cli.docs.error.unknown_key", "cli.docs.error.unknown_key", "missing")
        and catalog.select(None) is catalog
    )


async def _test_local_cli_docs_merge():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        local = _local_doc_dir(root)
        payload = _docs_payload(root)
        payload["packages"].append(
            {
                "key": "cli",
                "group": "cli",
                "dist": "akari-bot-cli",
                "name": "cli",
                "version": "0.0.1",
                "title": "远端 CLI",
                "summary": "",
                "doc_path": str(local),
                "pages": [],
            }
        )
        instance = _FakeInstance(root, {"docs": _proc(payload)})
        plain = _FakeInstance(root, {"docs": _proc(_docs_payload(root))})
        with patch.object(docs_catalog, "CLI_DOC_PATH", local):
            merged = docs_catalog.load_catalog(instance)
            without = docs_catalog.load_catalog(plain, include_cli=False)
        cli = [package for package in merged.packages if package.key == "cli"]
        pages = [page.path for page in cli[0].pages] if cli else []
    return (
        len(cli) == 1
        and cli[0].title == "cli"
        and cli[0].version == _local_version()
        and pages == ["index.md", "commands.md"]
        and "cli" in merged.keys()
        and "cli" not in without.keys()
    )


async def _test_registry_fallback_builds_minimal_entries():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        base = Path(raw)
        instance_root = base / "instance"
        package_root = base / "pkg"
        doc = package_root / "docs"
        doc.mkdir(parents=True)
        (doc / "index.md").write_text("# 包首页\n", encoding="utf-8")
        (doc / "notes.md").write_text("正文\n", encoding="utf-8")
        (doc / "config").mkdir(exist_ok=True)
        (doc / "config" / "docs.toml").write_text(
            'title = "wiki"\ncategory = "知识查询"\ncategory_order = 20\n', encoding="utf-8"
        )
        registry = {
            "packages": [
                {
                    "name": "wiki",
                    "kind": "module",
                    "dist": "akari-bot-module-wiki",
                    "version": "1.0.0",
                    "root": str(package_root),
                },
                {
                    "name": "nodocs",
                    "kind": "module",
                    "dist": "akari-bot-module-nodocs",
                    "version": "1.0.0",
                    "root": str(base / "missing"),
                },
            ]
        }
        instance = _FakeInstance(
            instance_root,
            {
                "docs": _proc(returncode=2, stderr="module not found: akaribot.core.entrypoints.docs"),
                "registry": _proc(registry),
            },
        )
        catalog = docs_catalog.load_catalog(instance, include_cli=False)
        package = catalog.packages[0]
        titles = [(page.path, page.title) for page in package.pages]
    return (
        catalog.keys() == ("wiki",)
        and package.doc_path == doc
        and package.title == "wiki"
        and package.category == "知识查询"
        and package.category_order == 20
        and titles == [("index.md", "概览"), ("notes.md", "notes")]
        and len(catalog.warnings) == 1
        and "registry" in catalog.warnings[0]
    )


async def _test_unsupported_schema_falls_back():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        instance = _FakeInstance(
            root,
            {
                "docs": _proc({"schema": 2, "packages": []}),
                "registry": _proc({"packages": []}),
            },
        )
        catalog = docs_catalog.load_catalog(instance, include_cli=False)
        calls = instance.calls
    return catalog.keys() == () and len(catalog.warnings) == 1 and calls[0][0] == "docs" and calls[1][0] == "registry"


async def _test_registry_failure_keeps_warnings():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        instance = _FakeInstance(
            root,
            {
                "docs": RuntimeError("no interpreter"),
                "registry": _proc(returncode=1, stderr="boom"),
            },
        )
        catalog = docs_catalog.load_catalog(instance, include_cli=False)
    return catalog.keys() == () and len(catalog.warnings) == 2 and "no interpreter" in catalog.warnings[0]


async def _test_locale_pages_are_excluded_from_default_catalog():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        payload = _docs_payload(root)
        payload["packages"][0]["pages"].append(_page("en-US/index.md", "Docs", 0))
        instance = _FakeInstance(root, {"docs": _proc(payload)})
        default = docs_catalog.load_catalog(instance, include_cli=False, locales=("en-US",))
        plain = docs_catalog.load_catalog(instance, include_cli=False)
    return "en-US/index.md" not in [page.path for page in default.packages[0].pages] and "en-US/index.md" in [
        page.path for page in plain.packages[0].pages
    ]


async def _test_summary_flag_and_legacy_fallback():
    class _SequentialInstance:
        def __init__(self, root: Path, replies: list[object]) -> None:
            self.root = Path(root)
            self._replies = list(replies)
            self.calls: list[tuple[str, ...]] = []

        def run_core_capture(self, entrypoint: str, *args: str, timeout: float | None = None, **env: str):
            self.calls.append((entrypoint, *args))
            return self._replies.pop(0)

    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        summary_ok = _SequentialInstance(root, [_proc(_docs_payload(root))])
        catalog_ok = docs_catalog.load_catalog(summary_ok, include_cli=False, summary=True)

        fallback = _SequentialInstance(
            root,
            [
                _proc(returncode=2, stderr="error: unrecognized arguments: --summary"),
                _proc(_docs_payload(root)),
            ],
        )
        catalog_fallback = docs_catalog.load_catalog(fallback, include_cli=False, summary=True)
    return (
        summary_ok.calls == [("docs", "list", "--json", "--summary")]
        and catalog_ok.keys() == ("wiki",)
        and fallback.calls == [("docs", "list", "--json", "--summary"), ("docs", "list", "--json")]
        and catalog_fallback.keys() == ("wiki",)
        and len(catalog_fallback.warnings) == 1
    )


@func_case
async def test_docs_catalog(tester: Tester):
    """cli.docs_engine.catalog 文档目录解析与回退测试"""
    await tester.test(_test_parse_docs_payload, "解析 docs list 清单与警告并按 order 排序")
    await tester.test(_test_summary_flag_and_legacy_fallback, "summary 选项传递 --summary 并在不支持时重试常规调用")
    await tester.test(_test_locale_pages_are_excluded_from_default_catalog, "默认页面清单排除语言子目录")
    await tester.test(_test_select_filters_and_rejects_unknown, "select 过滤并拒绝未知 key")
    await tester.test(_test_local_cli_docs_merge, "CLI 本机文档覆盖同名远程条目")
    await tester.test(_test_registry_fallback_builds_minimal_entries, "docs 入口不可用时回退至 registry")
    await tester.test(_test_unsupported_schema_falls_back, "清单版本不支持时回退至 registry")
    await tester.test(_test_registry_failure_keeps_warnings, "2 个入口均失败时返回空目录并保留警告")
    return tester
