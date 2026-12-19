"""`docs` 入口的单元测试。

发现过程仅静态扫描目录，无需加载目标包，测试统一通过模拟 entry point 与模拟 `find_spec` 注入包目录。
同时覆盖 `docs.toml`、front matter、隐藏页面、无文档告警、符号链接越界、目录扫描回退与命令行输出。
"""

import io
import json
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from akaribot.core.entrypoints import docs
from akaribot.testing import Tester, func_case


class _Spec:
    def __init__(self, locations: list[str] | None = None, origin: str | None = None):
        self.submodule_search_locations = list(locations or [])
        self.origin = origin


class _Dist:
    def __init__(
        self,
        name: str,
        version: str,
        summary: str = "",
        direct_url: str | None = None,
        requires: list[str] | None = None,
    ):
        self.name = name
        self.version = version
        self.metadata = {"Summary": summary}
        self._direct_url = direct_url
        self.requires = requires or []

    def read_text(self, filename: str) -> str | None:
        return self._direct_url if filename == "direct_url.json" else None


class _EntryPoint:
    def __init__(self, name: str, value: str, dist: _Dist | None = None):
        self.name = name
        self.value = value
        self.dist = dist


def _locator(mapping: dict[str, _Spec]):
    def find_spec(name: str) -> _Spec | None:
        return mapping.get(name)

    return find_spec


def _make_package(root: Path, import_path: str, files: dict[str, str]) -> _Spec:
    directory = root.joinpath(*import_path.split("."))
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "__init__.py").write_text("", encoding="utf-8")
    for name, text in files.items():
        target = directory / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return _Spec([str(directory)])


def _item(payload: dict, key: str) -> dict:
    return next(item for item in payload["packages"] if item["key"] == key)


def _test_metadata_and_sorting():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        specs = {
            "akaribot.core": _make_package(
                root, "akaribot.core", {"docs/index.md": "# 核心\n", "docs/guide.md": "# 指南\n"}
            ),
            "akaribot.modules.alpha": _make_package(
                root,
                "akaribot.modules.alpha",
                {
                    "docs/index.md": "# Alpha\n",
                    "docs/config/global/docs.global.json": '{"order": 10, "overview": false}',
                },
            ),
            "akaribot.modules.beta": _make_package(
                root,
                "akaribot.modules.beta",
                {"docs/index.md": "# Beta\n", "docs/config/global/docs.global.toml": "order = 10\n"},
            ),
            "akaribot.modules.zebra": _make_package(
                root,
                "akaribot.modules.zebra",
                {"docs/index.md": "# Zebra\n", "docs/config/global/docs.global.toml": "order = 20\n"},
            ),
            "akaribot.adapters.bot": _make_package(
                root,
                "akaribot.adapters.bot",
                {"docs/index.md": "# Bot\n", "docs/config/global/docs.global.toml": "order = 5\n"},
            ),
            "akaribot.assets.brand": _make_package(root, "akaribot.assets.brand", {"docs/index.md": "# 品牌\n"}),
            "html2text": _make_package(root, "html2text", {"docs/index.md": "# HTML\n"}),
        }
        editable = '{"dir_info": {"editable": true}}'
        entry_points = [
            _EntryPoint("html2text", "html2text", _Dist("akari-bot-html2text", "2024.2.26", "HTML to text")),
            _EntryPoint("core", "akaribot.core", _Dist("akari-bot-core", "0.1.0", "核心运行时")),
            _EntryPoint(
                "module-zebra", "akaribot.modules.zebra", _Dist("akari-bot-module-zebra", "1.0.0", "", editable)
            ),
            _EntryPoint("module-beta", "akaribot.modules.beta"),
            _EntryPoint(
                "module-alpha",
                "akaribot.modules.alpha",
                _Dist(
                    "akari-bot-module-alpha",
                    "1.0.0",
                    requires=[
                        "akari-bot-core>=0.1.0,<1.0",
                        "orjson>=3.10.9,<4.0.0",
                        "beautifulsoup4>=4.11.1,<5.0.0; extra == 'docs'",
                    ],
                ),
            ),
            _EntryPoint("adapter-bot", "akaribot.adapters.bot", _Dist("akari-bot-adapter-bot", "1.0.0")),
            _EntryPoint("assets-brand", "akaribot.assets.brand", _Dist("akari-bot-assets-brand", "1.0.0")),
        ]
        payload = docs.collect(entry_points=lambda: entry_points, find_spec=_locator(specs))

    keys = [item["key"] for item in payload["packages"]]
    groups = [item["group"] for item in payload["packages"]]
    core = _item(payload, "core")
    alpha = _item(payload, "module-alpha")
    beta = _item(payload, "module-beta")
    zebra = _item(payload, "module-zebra")
    return (
        payload["schema"] == 1
        and keys
        == [
            "core",
            "module-alpha",
            "module-beta",
            "module-zebra",
            "adapter-bot",
            "assets-brand",
            "html2text",
        ]
        and groups == ["core", "module", "module", "module", "adapter", "asset", "library"]
        and core["dist"] == "akari-bot-core"
        and core["name"] == "core"
        and core["version"] == "0.1.0"
        and core["summary"] == "核心运行时"
        and core["title"] == "core"
        and core["order"] == 500
        and core["editable"] is False
        and core["overview"] is True
        and _item(payload, "module-alpha")["overview"] is False
        and core["doc_path"] == str((root / "akaribot" / "core" / "docs").resolve())
        and core["languages"]
        == {
            "zh_cn": "简体中文",
            "zh_tw": "繁體中文",
            "en_us": "English",
            "ja_jp": "日本語",
            "ko_kr": "한국어",
        }
        and [Path(page["path"]).name for page in core["pages"]] == ["index.md", "guide.md"]
        and core["pages"][0]["title"] == "核心"
        and core["pages"][0]["path"] == "index.md"
        and alpha["dependencies"] == ["akari-bot-core>=0.1.0,<1.0", "orjson>=3.10.9,<4.0.0"]
        and beta["dist"] == "akari-bot-module-beta"
        and beta["version"] == "0+local"
        and beta["summary"] == ""
        and zebra["editable"] is True
        and _item(payload, "html2text")["group"] == "library"
    )


def _test_front_matter_overrides_titles():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        specs = {
            "akaribot.modules.demo": _make_package(
                root,
                "akaribot.modules.demo",
                {
                    "docs/index.md": "没有标题\n",
                    "docs/a.md": (
                        '---\ntitle: "自定义标题"\norder: 2\ndescription: 页面摘要\nsubmenu: 钩子\ntags: 忽略\n---\n# 正文标题\n'
                    ),
                    "docs/b.md": "# 正文标题\n",
                    "docs/c.md": "```\n# 代码块内标题\n```\n",
                    "docs/.hidden.md": "# 隐藏页\n",
                    "docs/.draft/inside.md": "# 草稿\n",
                },
            )
        }
        payload = docs.collect(
            entry_points=lambda: [_EntryPoint("module-demo", "akaribot.modules.demo")],
            find_spec=_locator(specs),
        )

    pages = _item(payload, "module-demo")["pages"]
    titles = {Path(page["path"]).name: page["title"] for page in pages}
    return (
        [Path(page["path"]).name for page in pages] == ["index.md", "a.md", "b.md", "c.md"]
        and pages[0]["title"] == "index"
        and titles["a.md"] == "自定义标题"
        and pages[1]["summary"] == "页面摘要"
        and pages[1]["order"] == 2
        and pages[1]["submenu"] == "钩子"
        and titles["b.md"] == "正文标题"
        and titles["c.md"] == "c"
        and ".hidden.md" not in titles
        and "inside.md" not in titles
    )


def _test_doc_meta_defaults_and_corruption():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        specs = {
            "akaribot.modules.coin": _make_package(root, "akaribot.modules.coin", {"docs/index.md": "# 硬币\n"}),
            "akaribot.modules.broken": _make_package(
                root,
                "akaribot.modules.broken",
                {"docs/index.md": "# 损坏\n", "docs/config/global/docs.global.toml": "[broken\n"},
            ),
            "akaribot.modules.wiki": _make_package(
                root,
                "akaribot.modules.wiki",
                {
                    "docs/index.md": "# 维基\n",
                    "docs/config/global/docs.global.toml": 'title = "维基"\nsummary = "文档摘要"\norder = 3\n',
                    "docs/config/docs.toml": 'title = "维基覆盖"\norder = 4\n',
                },
            ),
            "akaribot.modules.legacy": _make_package(
                root,
                "akaribot.modules.legacy",
                {
                    "docs/index.md": "# 旧布局\n",
                    "docs/doc.toml": 'title = "旧布局"\nsummary = "旧路径仍可读"\norder = 7\n',
                },
            ),
        }
        entry_points = [
            _EntryPoint("module-coin", "akaribot.modules.coin", _Dist("akari-bot-module-coin", "1.0.0", "硬币模块")),
            _EntryPoint(
                "module-broken", "akaribot.modules.broken", _Dist("akari-bot-module-broken", "1.0.0", "损坏模块")
            ),
            _EntryPoint("module-wiki", "akaribot.modules.wiki", _Dist("akari-bot-module-wiki", "1.0.0", "维基模块")),
            _EntryPoint(
                "module-legacy", "akaribot.modules.legacy", _Dist("akari-bot-module-legacy", "1.0.0", "旧布局模块")
            ),
        ]
        payload = docs.collect(entry_points=lambda: entry_points, find_spec=_locator(specs))

    coin = _item(payload, "module-coin")
    broken = _item(payload, "module-broken")
    wiki = _item(payload, "module-wiki")
    legacy = _item(payload, "module-legacy")
    return (
        coin["title"] == "coin"
        and coin["summary"] == "硬币模块"
        and coin["order"] == 500
        and broken["title"] == "broken"
        and broken["summary"] == "损坏模块"
        and broken["order"] == 500
        and any("docs.global.toml" in warning and "module-broken" in warning for warning in payload["warnings"])
        and wiki["title"] == "维基覆盖"
        and wiki["summary"] == "文档摘要"
        and wiki["order"] == 4
        and legacy["title"] == "旧布局"
        and legacy["summary"] == "旧路径仍可读"
        and legacy["order"] == 7
        and len(payload["packages"]) == 4
    )


def _test_doc_logo_metadata():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        brand = _make_package(
            root,
            "akaribot.assets.brand",
            {
                "docs/index.md": "# 品牌\n",
                "docs/config/global/docs.global.toml": (
                    "brand = true\n"
                    'logo = "akaribot_logo.png"\n'
                    'logo_dark = "akaribot_logo_dark.png"\n'
                    'avatar = "akaribot_avatar.jpg"\n'
                    'character = "character.png"\n'
                    'credits = "credits.txt"\n'
                    'pixel_runtime = "pixel/review/pixel_runtime.zip"\n'
                    'pixel_worker = "pixel/review/pyodide-worker.js"\n'
                ),
                "akaribot_logo.png": "png",
                "akaribot_logo_dark.png": "png",
                "akaribot_avatar.jpg": "jpg",
                "character.png": "png",
                "credits.txt": "credits",
                "pixel/review/pixel_runtime.zip": "zip",
                "pixel/review/pyodide-worker.js": "js",
            },
        )
        escaped = _make_package(
            root,
            "akaribot.assets.other",
            {
                "docs/index.md": "# 其他\n",
                "docs/config/global/docs.global.toml": (
                    'logo = "../../outside.png"\n'
                    'logo_dark = "../../outside-dark.png"\n'
                    'avatar = "../../outside.jpg"\n'
                    'character = "../../outside-character.png"\n'
                    'credits = "../../outside-credits.txt"\n'
                    'pixel_runtime = "../../outside.zip"\n'
                    'pixel_worker = "../../outside.js"\n'
                ),
            },
        )
        entry_points = [
            _EntryPoint("assets-brand", "akaribot.assets.brand"),
            _EntryPoint("assets-other", "akaribot.assets.other"),
        ]
        payload = docs.collect(
            entry_points=lambda: entry_points,
            find_spec=_locator({"akaribot.assets.brand": brand, "akaribot.assets.other": escaped}),
        )
    brand_item = _item(payload, "assets-brand")
    other_item = _item(payload, "assets-other")
    return (
        brand_item["brand"] is True
        and brand_item["logo"] == str((root / "akaribot" / "assets" / "brand" / "akaribot_logo.png").resolve())
        and brand_item["logo_dark"]
        == str((root / "akaribot" / "assets" / "brand" / "akaribot_logo_dark.png").resolve())
        and brand_item["avatar"] == str((root / "akaribot" / "assets" / "brand" / "akaribot_avatar.jpg").resolve())
        and brand_item["character"] == str((root / "akaribot" / "assets" / "brand" / "character.png").resolve())
        and brand_item["credits"] == str((root / "akaribot" / "assets" / "brand" / "credits.txt").resolve())
        and brand_item["pixel_runtime"]
        == str((root / "akaribot" / "assets" / "brand" / "pixel" / "review" / "pixel_runtime.zip").resolve())
        and brand_item["pixel_worker"]
        == str((root / "akaribot" / "assets" / "brand" / "pixel" / "review" / "pyodide-worker.js").resolve())
        and other_item["logo"] == ""
        and other_item["logo_dark"] == ""
        and other_item["avatar"] == ""
        and other_item["character"] == ""
        and other_item["credits"] == ""
        and other_item["pixel_runtime"] == ""
        and other_item["pixel_worker"] == ""
        and any("logo 指向包目录之外" in warning for warning in payload["warnings"])
        and any("logo_dark 指向包目录之外" in warning for warning in payload["warnings"])
        and any("avatar 指向包目录之外" in warning for warning in payload["warnings"])
        and any("character 指向包目录之外" in warning for warning in payload["warnings"])
        and any("credits 指向包目录之外" in warning for warning in payload["warnings"])
        and any("pixel_runtime 指向包目录之外" in warning for warning in payload["warnings"])
        and any("pixel_worker 指向包目录之外" in warning for warning in payload["warnings"])
    )


def _test_category_is_single_string():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        specs = {
            "akaribot.modules.one": _make_package(
                root,
                "akaribot.modules.one",
                {
                    "docs/index.md": "# One\n",
                    "docs/config/global/docs.global.toml": 'category = "知识查询"\ncategory_order = 20\n',
                },
            ),
            "akaribot.modules.many": _make_package(
                root,
                "akaribot.modules.many",
                {
                    "docs/index.md": "# Many\n",
                    "docs/config/global/docs.global.toml": 'category = ["知识查询", "实用工具"]\n',
                },
            ),
        }
        payload = docs.collect(
            entry_points=lambda: [
                _EntryPoint("module-one", "akaribot.modules.one"),
                _EntryPoint("module-many", "akaribot.modules.many"),
            ],
            find_spec=_locator(specs),
        )
    one = _item(payload, "module-one")
    many = _item(payload, "module-many")
    return (
        one["category"] == "知识查询"
        and one["category_order"] == 20
        and many["category"] == ""
        and any("category" in warning and "module-many" in warning for warning in payload["warnings"])
    )


def _test_development_page_sorts_last():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        specs = {
            "akaribot.modules.demo": _make_package(
                root,
                "akaribot.modules.demo",
                {
                    "docs/index.md": "# Demo\n",
                    "docs/guide.md": "---\norder: 1\n---\n# 指南\n",
                    "docs/development.md": "---\norder: 0\n---\n# 安装与开发\n",
                },
            )
        }
        payload = docs.collect(
            entry_points=lambda: [_EntryPoint("module-demo", "akaribot.modules.demo")],
            find_spec=_locator(specs),
        )
    pages = _item(payload, "module-demo")["pages"]
    return [Path(page["path"]).name for page in pages] == ["index.md", "guide.md", "development.md"]


def _test_hidden_package_is_skipped():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        specs = {
            "akaribot.modules.hidden": _make_package(
                root,
                "akaribot.modules.hidden",
                {"docs/index.md": "# 隐藏\n", "docs/config/global/docs.global.toml": "hidden = true\n"},
            ),
            "akaribot.modules.visible": _make_package(root, "akaribot.modules.visible", {"docs/index.md": "# 可见\n"}),
        }
        payload = docs.collect(
            entry_points=lambda: [
                _EntryPoint("module-hidden", "akaribot.modules.hidden"),
                _EntryPoint("module-visible", "akaribot.modules.visible"),
            ],
            find_spec=_locator(specs),
        )
    return [item["key"] for item in payload["packages"]] == ["module-visible"] and not any(
        "module-hidden" in warning for warning in payload["warnings"]
    )


def _test_missing_documentation_is_reported():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        specs = {
            "akaribot.modules.empty": _make_package(
                root, "akaribot.modules.empty", {"docs/notes.txt": "不是 Markdown\n"}
            ),
            "akaribot.modules.absent": _make_package(root, "akaribot.modules.absent", {"__init__.py": ""}),
        }
        payload = docs.collect(
            entry_points=lambda: [
                _EntryPoint("module-empty", "akaribot.modules.empty"),
                _EntryPoint("module-absent", "akaribot.modules.absent"),
                _EntryPoint("module-unknown", "akaribot.modules.unknown"),
            ],
            find_spec=_locator(specs),
        )
    warnings = "\n".join(payload["warnings"])
    return (
        payload["packages"] == []
        and "module-empty" in warnings
        and "未发现 Markdown 文档" in warnings
        and "module-absent" in warnings
        and "module-unknown" in warnings
        and "无法定位导入路径" in warnings
    )


def _test_symlink_escape_is_skipped():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        spec = _make_package(root, "akaribot.modules.demo", {"docs/index.md": "# 可见\n"})
        doc_dir = root / "akaribot" / "modules" / "demo" / "docs"
        outside = root / "outside.md"
        outside.write_text("# 外部\n", encoding="utf-8")
        try:
            (doc_dir / "escape.md").symlink_to(outside)
        except OSError:
            return True
        payload = docs.collect(
            entry_points=lambda: [_EntryPoint("module-demo", "akaribot.modules.demo")],
            find_spec=_locator({"akaribot.modules.demo": spec}),
        )
    pages = _item(payload, "module-demo")["pages"]
    return [Path(page["path"]).name for page in pages] == ["index.md"] and any(
        "escape.md" in warning and "指向文档目录之外" in warning for warning in payload["warnings"]
    )


def _test_directory_scan_fallback():
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        core_pkg = root / "core_pkg"
        modules_ns = root / "modules_ns"
        adapters_ns = root / "adapters_ns"
        for directory in (core_pkg / "docs", modules_ns / "coin" / "docs", modules_ns / "core" / "docs"):
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "index.md").write_text("# 文档\n", encoding="utf-8")
        (adapters_ns / "qqbot" / "docs").mkdir(parents=True, exist_ok=True)
        (adapters_ns / "qqbot" / "docs" / "index.md").write_text("# QQ\n", encoding="utf-8")
        specs = {
            "akaribot.core": _Spec([str(core_pkg)]),
            "akaribot.modules": _Spec([str(modules_ns)]),
            "akaribot.adapters": _Spec([str(adapters_ns)]),
            "akaribot.modules.core": _Spec([str(modules_ns / "core")]),
            "akaribot.modules.coin": _Spec([str(modules_ns / "coin")]),
            "akaribot.adapters.qqbot": _Spec([str(adapters_ns / "qqbot")]),
        }
        payload = docs.collect(entry_points=lambda: [], find_spec=_locator(specs))

    keys = [item["key"] for item in payload["packages"]]
    coin = _item(payload, "module-coin")
    return (
        keys == ["core", "builtin", "module-coin", "adapter-qqbot"]
        and coin["dist"] == "akari-bot-module-coin"
        and coin["name"] == "coin"
        and coin["group"] == "module"
        and coin["version"] == "0+local"
        and coin["summary"] == ""
        and coin["editable"] is True
        and coin["doc_path"] == str((modules_ns / "coin" / "docs").resolve())
        and _item(payload, "adapter-qqbot")["group"] == "adapter"
        and _item(payload, "core")["group"] == "core"
    )


def _test_stale_editable_metadata_is_supplemented():
    # 可编辑安装模式的元数据若缺失源码中的 `akaribot.docs` 声明，则按源码补充并发出告警。常规安装仅依据元数据。
    with TemporaryDirectory(prefix="akari-docs-") as raw:
        root = Path(raw)
        core_spec = _make_package(root / "src", "akaribot.core", {"docs/index.md": "# Core\n"})
        specs = {"akaribot.core": core_spec}
        dists = []
        for name, editable in (("coin", True), ("dice", False)):
            source = root / f"akari-bot-module-{name}"
            import_path = f"akaribot.modules.{name}"
            specs[import_path] = _make_package(source, import_path, {"docs/index.md": f"# {name}\n"})
            (source / "pyproject.toml").write_text(
                f'[project]\nname = "akari-bot-module-{name}"\n\n'
                f'[project.entry-points."akaribot.docs"]\nmodule-{name} = "{import_path}"\n',
                encoding="utf-8",
            )
            direct_url = json.dumps({"url": source.as_uri(), "dir_info": {"editable": editable}})
            dist = _Dist(f"akari-bot-module-{name}", "0.1.0", direct_url=direct_url)
            dist.entry_points = []
            dists.append(dist)
        with patch.object(docs.importlib.metadata, "distributions", return_value=dists):
            payload = docs.collect(
                entry_points=lambda: [_EntryPoint("core", "akaribot.core", _Dist("akari-bot-core", "0.1.0"))],
                find_spec=_locator(specs),
                stale_entries=docs._stale_docs_entries,
            )

    keys = [item["key"] for item in payload["packages"]]
    return (
        keys == ["core", "module-coin"]
        and _item(payload, "module-coin")["editable"] is True
        and any(warning.startswith("module-coin：") for warning in payload["warnings"])
    )


def _test_main_output_contract():
    payload = {
        "schema": 1,
        "packages": [
            {
                "key": "core",
                "group": "core",
                "title": "核心",
                "doc_path": "/tmp/core/docs",
                "pages": [{"title": "首页", "path": "/tmp/core/docss/index.md", "order": 500, "summary": ""}],
            }
        ],
        "warnings": ["提示"],
    }
    json_out = io.StringIO()
    json_err = io.StringIO()
    with patch.object(docs, "collect", return_value=payload), redirect_stdout(json_out), redirect_stderr(json_err):
        json_code = docs.main(["--json"])
        json_text = json_out.getvalue()
        json_stderr = json_err.getvalue()

    human_out = io.StringIO()
    human_err = io.StringIO()
    with patch.object(docs, "collect", return_value=payload), redirect_stdout(human_out), redirect_stderr(human_err):
        list_code = docs.main(["list"])
        human_text = human_out.getvalue()
        human_stderr = human_err.getvalue()

    try:
        with redirect_stderr(io.StringIO()):
            docs.main(["unknown"])
    except SystemExit as exc:
        bad_code = exc.code
    else:
        bad_code = None
    return (
        json_code == 0
        and json.loads(json_text) == payload
        and json_stderr == ""
        and list_code == 0
        and human_text.startswith("core\tcore\t核心\t1\t/tmp/core/docs")
        and "! 提示" in human_stderr
        and bad_code == 2
    )


def _test_api_catalog_covers_public_exports():
    from akaribot.core import api
    from akaribot.core.api import adapters
    from akaribot.core.entrypoints.docs import _api_catalog

    warnings: list[str] = []
    catalog = _api_catalog(warnings)
    groups = {group["name"]: group for group in catalog.get("groups", [])}
    assert not warnings
    assert set(groups) == {"akaribot.core.api", "akaribot.core.api.adapters"}
    for name, module in (("akaribot.core.api", api), ("akaribot.core.api.adapters", adapters)):
        entries = {entry["name"]: entry for entry in groups[name]["entries"]}
        assert set(entries) == set(module.__all__)
        assert all(entry["kind"] in {"class", "function", "constant"} for entry in entries.values())
        assert all(entry["description"] for entry in entries.values() if entry.get("source") == "core")
        assert all(
            method["description"]
            for entry in entries.values()
            for method in entry.get("methods", [])
            if method.get("source") == "core"
        )
    return True


def _test_api_catalog_without_instance_config():
    # 在线构建的文档站点使用缺少配置文件的实例，此时 API 目录的按需加载成员仍应全部可获取。用例必须在
    # 子进程中运行，配置目录与实例目录在 core 导入阶段即固定，进程内无法更换。
    from akaribot.core import api
    from akaribot.core.api import adapters

    expected = len(api.__all__) + len(adapters.__all__)
    code = (
        "import json, os, tempfile\n"
        "from pathlib import Path\n"
        'with tempfile.TemporaryDirectory(prefix="akari_docs_bare_") as raw:\n'
        "    root = Path(raw)\n"
        '    os.environ["AKARI_INSTANCE_DIR"] = str(root)\n'
        '    os.environ["AKARI_CONFIG_PATH"] = str(root / "config")\n'
        '    os.environ.pop("AKARI_CONFIG_READONLY", None)\n'
        "    from akaribot.core.entrypoints import docs\n"
        "    data = docs.collect()\n"
        '    core = next(item for item in data["packages"] if item["key"] == "core")\n'
        "    print(json.dumps({\n"
        '        "entries": sum(len(group["entries"]) for group in core["api_catalog"]["groups"]),\n'
        '        "warnings": data["warnings"],\n'
        '        "written": sorted(path.name for path in root.iterdir()),\n'
        "    }))\n"
    )
    try:
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300, check=False)
        payload = json.loads(result.stdout)
    except Exception:
        return False
    return (
        payload["entries"] == expected
        and payload["written"] == []
        and not any("API 目录" in warning for warning in payload["warnings"])
    )


def _test_summary_mode_skips_catalog_and_facts():
    with TemporaryDirectory() as raw:
        root = Path(raw)
        spec = _make_package(root, "akaribot.core", {"docs/index.md": "# 核心\n", "config.py": "VALUE = 1\n"})
        eps = [_EntryPoint("core", "akaribot.core", _Dist("akari-bot-core", "1.0.0"))]
        locate = _locator({"akaribot.core": spec})

        def fail_if_called(*args, **kwargs):
            raise AssertionError("summary 模式下不应执行该采集步骤")

        with patch.object(docs, "_api_catalog", side_effect=fail_if_called):
            data = docs.collect(entry_points=lambda: eps, find_spec=locate, summary=True)

        seen_summary: list[bool] = []

        def fake_collect(*, summary: bool = False):
            seen_summary.append(summary)
            return data

        out = io.StringIO()
        with patch.object(docs, "collect", side_effect=fake_collect), redirect_stdout(out):
            code = docs.main(["list", "--json", "--summary"])

    core = data["packages"][0]
    return (
        code == 0
        and seen_summary == [True]
        and json.loads(out.getvalue()) == data
        and core["api_catalog"] == {}
        and core["facts"] == {}
        and bool(core["languages"])
        and len(core["pages"]) == 1
    )


def _test_import_and_summary_do_not_prepare_sandbox():
    code = (
        "import json, os, sys, tempfile\n"
        "from pathlib import Path\n"
        'with tempfile.TemporaryDirectory(prefix="akari_docs_summary_") as raw:\n'
        "    root = Path(raw)\n"
        "    cfg = str(root / 'config')\n"
        '    os.environ["AKARI_INSTANCE_DIR"] = str(root)\n'
        '    os.environ["AKARI_CONFIG_PATH"] = cfg\n'
        "    from akaribot.core.entrypoints import docs\n"
        '    cfg_after_import = os.environ["AKARI_CONFIG_PATH"]\n'
        "    data = docs.collect(summary=True)\n"
        '    cfg_after_summary = os.environ["AKARI_CONFIG_PATH"]\n'
        '    core = next(item for item in data["packages"] if item["key"] == "core")\n'
        "    print(json.dumps({\n"
        '        "unchanged_import": cfg_after_import == cfg,\n'
        '        "unchanged_summary": cfg_after_summary == cfg,\n'
        '        "has_api": "akaribot.core.api" in sys.modules,\n'
        '        "has_tortoise": "tortoise" in sys.modules,\n'
        '        "written": sorted(path.name for path in root.iterdir()),\n'
        '        "has_languages": bool(core["languages"]),\n'
        '        "empty_catalog": core["api_catalog"] == {},\n'
        '        "empty_facts": all(item["facts"] == {} for item in data["packages"]),\n'
        "    }))\n"
    )
    try:
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, check=False)
        payload = json.loads(result.stdout)
    except Exception:
        return False
    return (
        result.returncode == 0
        and payload["unchanged_import"]
        and payload["unchanged_summary"]
        and not payload["has_api"]
        and not payload["has_tortoise"]
        and payload["written"] == []
        and payload["has_languages"]
        and payload["empty_catalog"]
        and payload["empty_facts"]
    )


def _test_brand_catalog_degrades_gracefully_when_brand_package_missing():
    from akaribot.core.entrypoints import doc_facts

    with TemporaryDirectory() as raw:
        brand_dir = Path(raw) / "assets" / "brand"
        (brand_dir / "pixel" / "characters" / "akari").mkdir(parents=True)
        (brand_dir / "pixel" / "characters" / "akari" / "features.py").write_text(
            'EXPRESSIONS = {"smile": object()}\n', encoding="utf-8"
        )
        warnings: list[str] = []
        with patch.object(doc_facts.importlib, "import_module", side_effect=ModuleNotFoundError("brand")):
            facts = doc_facts.collect_package_facts(brand_dir, warnings)
    return "brand_catalog" not in facts and warnings == []


@func_case
async def test_docs_entrypoint(tester: Tester):
    """core.entrypoints.docs 包文档清单入口测试"""
    await tester.test(_test_metadata_and_sorting, "元数据字段与分组排序")
    await tester.test(_test_front_matter_overrides_titles, "front matter 覆盖标题与页面排序")
    await tester.test(_test_doc_meta_defaults_and_corruption, "元数据默认、全局/用户覆盖与损坏告警")
    await tester.test(_test_doc_logo_metadata, "docs.global.toml 声明的站点标志按包目录解析并拒绝越界")
    await tester.test(_test_category_is_single_string, "分类仅接受单个字符串")
    await tester.test(_test_development_page_sorts_last, "开发页固定在页面列表末尾")
    await tester.test(_test_hidden_package_is_skipped, "hidden 包被跳过")
    await tester.test(_test_missing_documentation_is_reported, "无文档与无法定位的包产生告警")
    await tester.test(_test_symlink_escape_is_skipped, "符号链接逃逸被拒绝")
    await tester.test(_test_directory_scan_fallback, "entry point 为空时回退目录扫描")
    await tester.test(_test_stale_editable_metadata_is_supplemented, "可编辑安装元数据过期时按源码声明补入并告警")
    await tester.test(_test_main_output_contract, "命令行 JSON、常规文本输出与参数错误")
    await tester.test(_test_api_catalog_covers_public_exports, "自动 API 目录覆盖全部公开导出")
    await tester.test(_test_api_catalog_without_instance_config, "实例缺少配置文件时 API 目录仍完整，且不写入实例")
    await tester.test(_test_summary_mode_skips_catalog_and_facts, "summary 模式跳过 API 目录与结构化数据采集")
    await tester.test(_test_import_and_summary_do_not_prepare_sandbox, "导入阶段与 summary 模式不创建沙箱且不加载 ORM")
    await tester.test(
        _test_brand_catalog_degrades_gracefully_when_brand_package_missing, "缺少品牌包时品牌目录采集回退为空"
    )
    return tester
