"""``akaribot.cli.docs_engine.generator`` 的站点源码、侧边栏与路径约束测试。"""

import json
import os
from dataclasses import replace
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from akaribot.cli.docs_engine.config import (
    DocsConfig,
    DocsFooterConfig,
    DocsFooterLink,
    DocsLocaleConfig,
    DocsSiteConfig,
    DocsThemeConfig,
    load_config,
)
from akaribot.cli.docs_engine.generator import (
    _attach_generated,
    _generated_facts,
    _generated_payload,
    _link_api_references,
    generate,
)
from akaribot.cli.docs_engine.model import DocCatalog, DocPackage, DocPage, DocsError
from akaribot.cli.docs_engine.theme import ThemeSpec
from akaribot.testing import Tester, func_case


def _write(directory: Path, files: dict[str, bytes | str]) -> None:
    for relative, content in files.items():
        target = directory / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content, encoding="utf-8")


def _package(
    base: Path,
    files: dict[str, bytes | str],
    *,
    pages: tuple[DocPage, ...] = (),
    key: str = "demo",
    group: str = "module",
    title: str = "Demo",
    category: str = "",
    category_order: int = 500,
    logo: str = "",
    logo_dark: str = "",
    avatar: str = "",
    character: str = "",
    credits: str = "",
    pixel_runtime: str = "",
    pixel_worker: str = "",
    brand: bool = False,
    dependencies: tuple[str, ...] = (),
) -> DocPackage:
    doc_path = base / f"doc-{key}"
    doc_path.mkdir(parents=True, exist_ok=True)
    _write(doc_path, files)
    return DocPackage(
        key=key,
        group=group,
        dist=f"akari-bot-module-{key}",
        name=key,
        version="1.0.0",
        title=title,
        summary="示例包",
        doc_path=doc_path,
        pages=pages,
        category=category,
        category_order=category_order,
        logo=logo,
        logo_dark=logo_dark,
        avatar=avatar,
        character=character,
        credits=credits,
        pixel_runtime=pixel_runtime,
        pixel_worker=pixel_worker,
        brand=brand,
        dependencies=dependencies,
    )


def _docs(root: Path) -> DocsConfig:
    return DocsConfig(root=root)


async def _test_generate_site_layout():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        files = {
            "index.md": "# Demo\n",
            "guide/setup.md": "# 安装\n",
            "development.md": "# 安装与开发\n",
            "images/logo.png": b"\x89PNG\r\n",
            "notes.txt": "说明\n",
            "manual.pdf": b"%PDF-1.4",
            "payload.bin": b"\x00\x01",
        }
        pages = (
            DocPage("index.md", "概览", 0),
            DocPage("guide/setup.md", "安装", 10),
            DocPage("development.md", "安装与开发", 20),
        )
        package = _package(root, files, pages=pages)
        source = root / "cache" / "docs" / "src"
        source.mkdir(parents=True)
        (source / "stale.md").write_text("旧产物\n", encoding="utf-8")
        generate(DocCatalog(packages=(package,)), source, _docs(root))

        config = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
        index = (source / "index.md").read_text(encoding="utf-8")
        group = (source / "groups" / "module.md").read_text(encoding="utf-8")
        theme = (source / ".vitepress" / "theme" / "index.ts").read_text(encoding="utf-8")
        copied = {
            "index": (source / "demo" / "index.md").is_file(),
            "guide": (source / "demo" / "guide" / "setup.md").is_file(),
            "image": (source / "demo" / "images" / "logo.png").is_file(),
            "public_image": (source / "public" / "demo" / "images" / "logo.png").is_file(),
            "text": (source / "public" / "demo" / "notes.txt").is_file(),
            "pdf": (source / "public" / "demo" / "manual.pdf").is_file(),
            "binary": (source / "demo" / "payload.bin").exists(),
            "stale": (source / "stale.md").exists(),
            "custom_css": (source / ".vitepress" / "theme" / "custom.css").is_file(),
            "components": all(
                (source / ".vitepress" / "theme" / "components" / name).is_file()
                for name in ("ModuleMeta.vue", "NoticeBox.vue", "CommandUsage.vue")
            ),
        }
    return (
        copied
        == {
            "index": True,
            "guide": True,
            "image": True,
            "public_image": True,
            "text": True,
            "pdf": True,
            "binary": False,
            "stale": False,
            "custom_css": True,
            "components": True,
        }
        and config.startswith("// 由 akaribot docs 生成，请勿手动修改。")
        and '"cleanUrls": true' in config
        and '"provider": "local"' in config
        and '"base": "/"' in config
        and '"/demo/guide/setup"' in config
        and '"/demo/development"' in config
        and '"text": "Demo"' in config
        and "# 小可（AkariBot） · 文档" in index
        and "[Demo](/demo/)" in index
        and "示例包" in group
        and "DefaultTheme" in theme
        and all(name in theme for name in ("ModuleMeta", "NoticeBox", "CommandUsage"))
    )


async def _test_base_env_override():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(root, {"index.md": "# Demo\n"}, pages=(DocPage("index.md", "概览", 0),))
        source = root / "cache" / "docs" / "src"
        with patch.dict(os.environ, {"AKARIBOT_DOCS_BASE": "/sub"}):
            generate(DocCatalog(packages=(package,)), source, _docs(root))
        config = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
    return '"base": "/sub/"' in config


async def _test_rebuild_clears_read_only_directories():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(root, {"index.md": "# Demo\n"}, pages=(DocPage("index.md", "概览", 0),))
        source = root / "cache" / "docs" / "src"
        catalog = DocCatalog(packages=(package,))
        config = _docs(root)
        generate(catalog, source, config)
        # 从只读安装目录复制的模板在构建目录中仍为只读，重建时必须先补充权限才能清空。
        for directory in _directories(source):
            os.chmod(directory, 0o500)
        try:
            generate(catalog, source, config)
            rebuilt = (source / "index.md").is_file()
        finally:
            if source.exists():
                for directory in _directories(source):
                    directory.chmod(0o700)
    return rebuilt


def _directories(root: Path) -> list[Path]:
    return [root, *(path for path in root.rglob("*") if path.is_dir())]


async def _test_generate_rejects_source_outside_cache():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(root, {"index.md": "# Demo\n"}, pages=(DocPage("index.md", "概览", 0),))
        outside = root / "elsewhere" / "src"
        try:
            generate(DocCatalog(packages=(package,)), outside, _docs(root))
        except DocsError as exc:
            error = (str(exc), outside.exists())
        else:
            error = ("", outside.exists())
    return error == ("cli.docs.error.unsafe_path", False)


async def _test_generate_rejects_symlink_escape():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(root, {"index.md": "# Demo\n"}, pages=(DocPage("index.md", "概览", 0),))
        secret = root / "secret.md"
        secret.write_text("机密\n", encoding="utf-8")
        os.symlink(secret, package.doc_path / "leak.md")
        source = root / "cache" / "docs" / "src"
        try:
            generate(DocCatalog(packages=(package,)), source, _docs(root))
        except DocsError as exc:
            error = str(exc)
        else:
            error = ""
    return error == "cli.docs.error.unsafe_path"


async def _test_package_without_pages_gets_placeholder():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(root, {})
        source = root / "cache" / "docs" / "src"
        generate(DocCatalog(packages=(package,)), source, _docs(root))
        text = (source / "demo" / "index.md").read_text(encoding="utf-8")
        config = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
    return text.startswith("# Demo") and '"/demo/"' in config


async def _test_unsafe_package_key_is_rejected():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(root, {"index.md": "# Demo\n"}, pages=(DocPage("index.md", "概览", 0),))
        unsafe = DocPackage(
            key="../escape",
            group="module",
            dist="x",
            name="x",
            version="",
            title="X",
            summary="",
            doc_path=package.doc_path,
            pages=package.pages,
        )
        source = root / "cache" / "docs" / "src"
        try:
            generate(DocCatalog(packages=(unsafe,)), source, _docs(root))
        except DocsError as exc:
            error = str(exc)
        else:
            error = ""
    return error == "cli.docs.error.unsafe_path" and not (root / "cache" / "docs" / "escape").exists()


async def _test_cross_package_links_are_rewritten():
    def _package_at(key: str, files: dict[str, bytes | str]) -> DocPackage:
        doc_path = root / key / "docs"
        _write(doc_path, files)
        return DocPackage(
            key=key,
            group="module",
            dist=f"akari-bot-module-{key}",
            name=key,
            version="1.0.0",
            title=key.upper(),
            summary="",
            doc_path=doc_path,
            pages=(DocPage("index.md", "概览", 0),),
        )

    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package_a = _package_at(
            "a",
            {
                "index.md": (
                    "# A\n"
                    "[B 首页](../../b/docs/index.md)\n"
                    "[B 子页](../../b/docs/guide.md#start)\n"
                    "[B 子目录](../../b/docs/sub/index.md)\n"
                    "[B 资源](../../b/docs/files/manual.pdf)\n"
                    "[同包](guide.md)\n"
                    "[外链](https://example.com/x.md)\n"
                    "[绝对](/b/guide)\n"
                    "```\n[B 代码](../../b/docs/guide.md)\n```\n"
                ),
                "guide.md": "# A 指南\n",
            },
        )
        package_b = _package_at(
            "b",
            {"index.md": "# B\n", "guide.md": "# B 指南\n", "sub/index.md": "# 子目录\n", "files/manual.pdf": b"%PDF"},
        )
        source = root / "cache" / "docs" / "src"
        generate(
            DocCatalog(packages=(package_a,)),
            source,
            _docs(root),
            link_packages=(package_a, package_b),
        )
        text = (source / "a" / "index.md").read_text(encoding="utf-8")
    return (
        "[B 首页](/b/)" in text
        and "[B 子页](/b/guide#start)" in text
        and "[B 子目录](/b/sub/)" in text
        and "[B 资源](/b/files/manual.pdf)" in text
        and "[同包](guide.md)" in text
        and "[外链](https://example.com/x.md)" in text
        and "[绝对](/b/guide)" in text
        and "[B 代码](../../b/docs/guide.md)" in text
    )


async def _test_module_meta_is_injected_from_doc_toml():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(
            root,
            {
                "index.md": "# Demo\n\n简介。\n",
                "config/docs.toml": (
                    "schema = 1\n"
                    'title = "Demo"\n'
                    "[[meta.modules]]\n"
                    'name = "demo"\n'
                    'aliases = ["d"]\n'
                    'type = ["command"]\n'
                    'permission = "admin"\n'
                    "forced = true\n"
                ),
            },
            pages=(DocPage("index.md", "概览", 0),),
        )
        source = root / "cache" / "docs" / "src"
        generate(DocCatalog(packages=(package,)), source, _docs(root))
        text = (source / "demo" / "index.md").read_text(encoding="utf-8")
        component = (source / ".vitepress" / "theme" / "components" / "ModuleMeta.vue").is_file()
    return (
        component
        and "# Demo" in text
        and text.index("# Demo") < text.index("<ModuleMeta")
        and '"name":"demo"' in text
        and '"permission":"admin"' in text
        and '"forced":true' in text
    )


async def _test_package_without_meta_has_no_component():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(root, {"index.md": "# Demo\n"}, pages=(DocPage("index.md", "概览", 0),))
        source = root / "cache" / "docs" / "src"
        generate(DocCatalog(packages=(package,)), source, _docs(root))
        text = (source / "demo" / "index.md").read_text(encoding="utf-8")
    return "<ModuleMeta" not in text


async def _test_module_categories_and_parallel_tabs():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        alpha = _package(
            root,
            {"index.md": "# alpha\n", "expressions.md": "# 表达式详解\n", "development.md": "# 安装与开发\n"},
            pages=(
                DocPage("index.md", "alpha", 0),
                DocPage("expressions.md", "表达式详解", 10),
                DocPage("development.md", "安装与开发", 20),
            ),
            key="alpha",
            title="alpha",
            category="音游查询",
            category_order=100,
        )
        beta = _package(
            root,
            {"index.md": "# beta\n", "development.md": "# 安装与开发\n"},
            pages=(DocPage("index.md", "beta", 0), DocPage("development.md", "安装与开发", 10)),
            key="beta",
            title="beta",
            category="音游查询",
            category_order=100,
        )
        gamma = _package(
            root,
            {"index.md": "# gamma\n", "development.md": "# 安装与开发\n"},
            pages=(DocPage("index.md", "gamma", 0), DocPage("development.md", "安装与开发", 10)),
            key="gamma",
            title="gamma",
            category="实用工具",
            category_order=200,
        )
        core = _package(
            root,
            {"index.md": "# core\n", "guide.md": "# 指南\n"},
            pages=(DocPage("index.md", "概览", 0), DocPage("guide.md", "指南", 10)),
            key="core",
            group="core",
            title="core",
        )
        source = root / "cache" / "docs" / "src"
        theme_dir = root / "theme"
        theme_dir.mkdir()
        theme = ThemeSpec(
            name="test",
            version="1.0.0",
            source="file:test",
            root=root,
            theme_dir=theme_dir,
            package_dir=root,
            vitepress_version="1.6.4",
            node_major=18,
            config={"theme_config_key": "akari"},
        )
        generate(
            DocCatalog(packages=(alpha, beta, gamma, core)),
            source,
            DocsConfig(root=root, category_icons={"实用工具": "casino"}),
            theme=theme,
        )
        config = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
        start = config.index('"themeConfig": {')
        theme_config, _ = json.JSONDecoder().raw_decode(config[config.index("{", start) :])

    modules = next(item for item in theme_config["akari"]["sidebar"]["items"] if item["text"] == "模块")
    gaming, tools = modules["items"]
    core_group = next(item for item in theme_config["akari"]["sidebar"]["items"] if item["text"] == "核心")
    alpha_item = gaming["items"][0]
    native = theme_config["sidebar"]["/alpha/"][0]["items"]
    return (
        [category["text"] for category in modules["items"]] == ["音游查询", "实用工具"]
        and [package["text"] for package in gaming["items"]] == ["alpha", "beta"]
        and alpha_item["link"] == "/alpha/"
        and alpha_item["tabs"]
        == [
            {"text": "使用方法", "link": "/alpha/"},
            {"text": "表达式详解", "link": "/alpha/expressions"},
            {"text": "安装与开发", "link": "/alpha/development"},
        ]
        and [item["text"] for item in native] == ["使用方法", "表达式详解"]
        and all(item["link"] != "/alpha/development" for item in native)
        and gaming["icon"] == "music_note"
        and tools["icon"] == "casino"
        and "tabs" not in core_group["items"][0]
        and [item["text"] for item in core_group["items"]] == ["概览", "指南"]
        and tools["items"][0]["text"] == "gamma"
    )


async def _test_dependencies_reach_theme_config():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(
            root,
            {"index.md": "# Demo\n"},
            pages=(DocPage("index.md", "概览", 0),),
            dependencies=(
                "akari-bot-core>=0.1.0,<1.0",
                "orjson>=3.10.9,<4.0.0",
            ),
        )
        source = root / "cache" / "docs" / "src"
        theme_dir = root / "theme"
        theme_dir.mkdir()
        theme = ThemeSpec(
            name="test",
            version="1.0.0",
            source="file:test",
            root=root,
            theme_dir=theme_dir,
            package_dir=root,
            vitepress_version="1.6.4",
            node_major=18,
            config={"theme_config_key": "akari"},
        )
        generate(DocCatalog(packages=(package,)), source, _docs(root), theme=theme)
        config = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
        start = config.index('"themeConfig": {')
        theme_config, _ = json.JSONDecoder().raw_decode(config[config.index("{", start) :])

    dependencies = theme_config["akari"]["dependencies"]
    return (
        dependencies["demo"] == ["akari-bot-core>=0.1.0,<1.0", "orjson>=3.10.9,<4.0.0"]
        and dependencies["akari-bot-module-demo"] == dependencies["demo"]
    )


async def _test_site_branding_home_and_group_icons():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        (root / "assets").mkdir()
        (root / "assets" / "logo.svg").write_text("<svg>logo</svg>\n", encoding="utf-8")
        (root / "assets" / "favicon.ico").write_bytes(b"icon")
        package = _package(root, {"index.md": "# Demo\n"}, pages=(DocPage("index.md", "概览", 0),))
        source = root / "cache" / "docs" / "src"
        theme_dir = root / "theme"
        theme_dir.mkdir()
        theme = ThemeSpec(
            name="test",
            version="1.0.0",
            source="file:test",
            root=root,
            theme_dir=theme_dir,
            package_dir=root,
            vitepress_version="1.6.4",
            node_major=18,
            config={"theme_config_key": "akari"},
        )
        config = DocsConfig(
            root=root,
            site=DocsSiteConfig(base="/docs/", logo="assets/logo.svg", favicon="assets/favicon.ico"),
            theme=DocsThemeConfig(color="#d69cdd"),
            icons={"home": "dashboard", "module": "widgets"},
        )
        generate(DocCatalog(packages=(package,)), source, config, theme=theme)
        generated = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
        start = generated.index('"themeConfig": {')
        theme_config, _ = json.JSONDecoder().raw_decode(generated[generated.index("{", start) :])
        sidebar = theme_config["akari"]["sidebar"]["items"]
        logo = (source / "public" / "brand-logo.svg").read_text(encoding="utf-8")
        favicon = (source / "public" / "site-favicon.ico").read_bytes()
    return (
        logo == "<svg>logo</svg>\n"
        and favicon == b"icon"
        and theme_config["akari"]["appBar"]["logo"] == "/brand-logo.svg"
        and theme_config["akari"]["settings"]["defaults"]["color"] == "#d69cdd"
        and '"href": "/docs/site-favicon.ico"' in generated
        and sidebar[0] == {"text": "首页", "link": "/", "icon": "dashboard"}
        and next(item for item in sidebar if item["text"] == "模块")["icon"] == "widgets"
    )


async def _test_bundled_theme_color_injects_css():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(root, {"index.md": "# Demo\n"}, pages=(DocPage("index.md", "概览", 0),))
        source = root / "cache" / "docs" / "src"
        config = DocsConfig(root=root, theme=DocsThemeConfig(color="#112233"))
        generate(DocCatalog(packages=(package,)), source, config)
        generated = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
    return '"style"' in generated and "--vp-c-brand-1:#112233" in generated


async def _test_external_theme_config():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        theme_dir = root / "theme"
        theme_dir.mkdir()
        (theme_dir / "head.ts").write_text("export function akariHead() { return [] }\n", encoding="utf-8")
        (theme_dir / "markdown.ts").write_text("export function akariMarkdown() {}\n", encoding="utf-8")
        theme = ThemeSpec(
            name="akari-docs",
            version="1.2.3",
            source="file:template",
            root=root,
            theme_dir=theme_dir,
            package_dir=root,
            vitepress_version="2.0.0-alpha.21",
            node_major=22,
            dependencies={"vitepress": "2.0.0-alpha.21"},
            install_mode="install",
            config={
                "appearance": False,
                "clean_urls": True,
                "custom_element_prefixes": ["m3e-"],
                "head_module": "head.ts",
                "head_export": "akariHead",
                "markdown_module": "markdown.ts",
                "markdown_export": "akariMarkdown",
                "theme_config_key": "akari",
                "search": {"provider": "local"},
            },
            digest="theme-digest",
        )
        package = _package(root, {"index.md": "# Demo\n"}, pages=(DocPage("index.md", "概览", 0),))
        source = root / "cache" / "docs" / "src"
        generate(DocCatalog(packages=(package,)), source, _docs(root), theme=theme)
        config = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
        copied = (source / ".vitepress" / "theme" / "head.ts").is_file()
    return (
        copied
        and 'import { akariHead } from "./theme/head.ts"' in config
        and 'import { akariMarkdown } from "./theme/markdown.ts"' in config
        and "head: [...akariHead(), ..." in config
        and '"rel": "icon"' in config
        and "akariMarkdown(md)" in config
        and '"akari":' in config
        and '"appBar"' in config
        and '"items"' in config
        and "isCustomElement" in config
        and '"appearance": false' in config
    )


async def _test_webp_conversion_defaults_and_override():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        theme_dir = root / "theme"
        theme_dir.mkdir()
        (theme_dir / "vite.ts").write_text("export function akariBuildEnd() {}\n", encoding="utf-8")
        theme = ThemeSpec(
            name="akari-docs",
            version="1.2.3",
            source="file:template",
            root=root,
            theme_dir=theme_dir,
            package_dir=root,
            vitepress_version="2.0.0-alpha.21",
            node_major=22,
            config={"hooks_module": "vite.ts", "build_export": "akariBuildEnd"},
        )
        package = _package(root, {"index.md": "# Demo\n"}, pages=(DocPage("index.md", "概览", 0),))
        source = root / "cache" / "docs" / "src"
        generate(DocCatalog(packages=(package,)), source, _docs(root), theme=theme)
        defaults = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
        (root / "docs.toml").write_text("[build]\nwebp = false\nwebp_keep_original = false\n", encoding="utf-8")
        generate(DocCatalog(packages=(package,)), source, load_config(SimpleNamespace(root=root)), theme=theme)
        overridden = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
    return (
        "buildEnd: akariBuildEnd({ webp: true, keepOriginal: true })" in defaults
        and "buildEnd: akariBuildEnd({ webp: false, keepOriginal: false })" in overridden
    )


async def _test_site_favicon_and_logo_defaults():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        brand_logo = root / "brand-logo.png"
        brand_logo.write_bytes(b"\x89PNG\r\n")
        brand_avatar = root / "brand-avatar.jpg"
        brand_avatar.write_bytes(b"\xff\xd8\xff")
        package = _package(
            root,
            {"index.md": "# 用法\n"},
            pages=(DocPage("index.md", "用法", 0),),
            logo=str(brand_logo),
            avatar=str(brand_avatar),
        )
        source = root / "cache" / "docs" / "src"
        generate(DocCatalog(packages=(package,)), source, DocsConfig(root=root))
        favicon_copied = (source / "public" / "site-favicon.ico").is_file()
        logo_copied = (source / "public" / "brand-logo.png").is_file()
        theme_config = _theme_config(source)
        plain = _package(root, {"index.md": "# 用法\n"}, key="plain", pages=(DocPage("index.md", "用法", 0),))
        generate(DocCatalog(packages=(plain,)), source, DocsConfig(root=root))
        fallback = _theme_config(source)
        generate(
            DocCatalog(packages=(package,)),
            source,
            DocsConfig(root=root, site=DocsSiteConfig(logo="brand-logo.png", favicon="/static/icon.svg")),
        )
        override = _theme_config(source)
        head = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
    return (
        favicon_copied
        and logo_copied
        and theme_config["logo"] == "/brand-logo.png"
        and fallback["logo"] == "/brand-logo.png"
        and override["logo"] == "/brand-logo.png"
        and "/static/icon.svg" in head
    )


async def _test_chat_avatar_from_package_and_favicon():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        avatar = root / "brand-avatar.jpg"
        avatar.write_bytes(b"\xff\xd8\xff")
        package = _package(
            root,
            {"index.md": "# 用法\n"},
            pages=(DocPage("index.md", "用法", 0),),
            avatar=str(avatar),
        )
        theme_dir = root / "theme"
        theme_dir.mkdir()
        theme = ThemeSpec(
            name="test",
            version="1.0.0",
            source="file:test",
            root=root,
            theme_dir=theme_dir,
            package_dir=root,
            vitepress_version="2.0.0-alpha.21",
            node_major=22,
            config={"theme_config_key": "akari"},
        )
        source = root / "cache" / "docs" / "src"
        generate(DocCatalog(packages=(package,)), source, DocsConfig(root=root), theme=theme)
        copied = (source / "public" / "brand-avatar.jpg").is_file()
        config = _theme_config(source)
        generate(
            DocCatalog(
                packages=(
                    _package(root, {"index.md": "# 用法\n"}, key="plain", pages=(DocPage("index.md", "用法", 0),)),
                )
            ),
            source,
            DocsConfig(root=root),
            theme=theme,
        )
        fallback = _theme_config(source)
    return (
        copied
        and config["akari"]["chatAvatar"] == "/brand-avatar.jpg"
        and fallback["akari"]["chatAvatar"] == "/brand-avatar.png"
    )


async def _test_brand_package_slots_and_fallback():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        files = {
            "logo.svg": "<svg>day</svg>\n",
            "logo-dark.svg": "<svg>night</svg>\n",
            "avatar.jpg": b"\xff\xd8\xff",
            "character.png": b"\x89PNG\r\n",
            "credits.txt": "credits\n",
        }
        paths = {}
        for name, content in files.items():
            path = root / name
            path.write_text(content, encoding="utf-8") if isinstance(content, str) else path.write_bytes(content)
            paths[name] = str(path)
        package = _package(
            root,
            {"index.md": "# 用法\n"},
            pages=(DocPage("index.md", "用法", 0),),
            logo=paths["logo.svg"],
            logo_dark=paths["logo-dark.svg"],
            avatar=paths["avatar.jpg"],
            character=paths["character.png"],
            credits=paths["credits.txt"],
            brand=True,
        )
        theme_dir = root / "theme"
        theme_dir.mkdir()
        theme = ThemeSpec(
            name="test",
            version="1.0.0",
            source="file:test",
            root=root,
            theme_dir=theme_dir,
            package_dir=root,
            vitepress_version="2.0.0-alpha.21",
            node_major=22,
            config={"theme_config_key": "akari"},
        )
        source = root / "cache" / "docs" / "src"
        generate(DocCatalog(packages=(package,)), source, DocsConfig(root=root), theme=theme)
        config = _theme_config(source)
        copied = {
            name: (source / "public" / name).is_file()
            for name in (
                "brand-logo.svg",
                "brand-logo-dark.svg",
                "brand-avatar.jpg",
                "brand-character.png",
                "brand-credits.txt",
            )
        }
        plain = _package(root, {"index.md": "# 用法\n"}, key="plain", pages=(DocPage("index.md", "用法", 0),))
        generate(DocCatalog(packages=(plain,)), source, DocsConfig(root=root), theme=theme)
        fallback = _theme_config(source)
    brand = config["akari"]["brand"]
    return (
        all(copied.values())
        and brand
        == {
            "logo": "/brand-logo.svg",
            "logoDark": "/brand-logo-dark.svg",
            "avatar": "/brand-avatar.jpg",
            "character": "/brand-character.png",
            "credits": "/brand-credits.txt",
        }
        and fallback["akari"]["brand"]["logo"] == "/brand-logo.png"
        and fallback["akari"]["brand"]["logoDark"] == "/brand-logo-dark.png"
        and fallback["akari"]["brand"]["avatar"] == "/brand-avatar.png"
        and fallback["akari"]["brand"]["character"] == "/brand-character.png"
    )


def _footer_theme(
    root: Path,
    brand: dict[str, str] | None = None,
    footer: DocsFooterConfig | None = None,
) -> tuple[dict, Path]:
    package = _package(
        root,
        {"index.md": "# 用法\n"},
        pages=(DocPage("index.md", "用法", 0),),
        **(brand or {}),
    )
    theme_dir = root / "theme"
    theme_dir.mkdir(exist_ok=True)
    theme = ThemeSpec(
        name="test",
        version="1.0.0",
        source="file:test",
        root=root,
        theme_dir=theme_dir,
        package_dir=root,
        vitepress_version="2.0.0-alpha.21",
        node_major=22,
        config={"theme_config_key": "akari"},
    )
    source = root / "cache" / "docs" / "src"
    config = DocsConfig(root=root, footer=footer) if footer is not None else DocsConfig(root=root)
    generate(DocCatalog(packages=(package,)), source, config, theme=theme)
    return _theme_config(source)["akari"]["footer"], source


async def _test_footer_about_defaults():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        character = root / "character.png"
        character.write_bytes(b"\x89PNG\r\n")
        footer, _ = _footer_theme(root, {"character": str(character), "brand": "true"})
    about = footer.get("about") or {}
    return (
        footer["message"] == "由 AkariBot 文档引擎生成"
        and about.get("title") == "关于小可"
        and len(about.get("text") or ()) == 2
        and about.get("image") == "/brand-character.png"
        and [action["icon"] for action in about.get("actions") or ()] == ["afdian", "github"]
        and [action["link"] for action in about.get("actions") or ()]
        == ["https://afdian.com/a/teahouse", "https://github.com/Teahouse-Studios/akari-bot"]
    )


async def _test_footer_image_and_icons_are_published():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        art = root / "art.png"
        art.write_bytes(b"\x89PNG\r\n")
        icon = root / "sponsor.svg"
        icon.write_text("<svg/>", encoding="utf-8")
        footer, source = _footer_theme(
            root,
            footer=DocsFooterConfig(
                image="art.png",
                text=("自定义说明",),
                links=(DocsFooterLink(text="赞助", link="https://example.test/sponsor", icon="sponsor.svg"),),
            ),
        )
        about = footer.get("about") or {}
        published = (
            (source / "public" / "footer-image.png").is_file(),
            (source / "public" / "footer-icon-1.svg").is_file(),
        )
    return (
        all(published)
        and about.get("image") == "/footer-image.png"
        and about.get("text") == ["自定义说明"]
        and about.get("actions")
        == [{"text": "赞助", "link": "https://example.test/sponsor", "icon": "/footer-icon-1.svg"}]
    )


async def _test_footer_disabled_hides_about():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        footer, _ = _footer_theme(root, footer=DocsFooterConfig(enabled=False))
    return "about" not in footer and footer["message"] == "由 AkariBot 文档引擎生成"


def _footer_site(root: Path, *, hook: bool) -> Path:
    package = _package(root, {"index.md": "# 用法\n"}, pages=(DocPage("index.md", "用法", 0),))
    theme_dir = root / "theme"
    _write(theme_dir, {"index.ts": "export default { enhanceApp() {} };\n"})
    if hook:
        _write(theme_dir, {"composables/useAkariConfig.ts": "export {};\n"})
    theme = ThemeSpec(
        name="test",
        version="1.0.0",
        source="file:test",
        root=root,
        theme_dir=theme_dir,
        package_dir=root,
        vitepress_version="2.0.0-alpha.21",
        node_major=22,
        config={"theme_config_key": "akari"},
    )
    source = root / "cache" / "docs" / "src"
    generate(DocCatalog(packages=(package,)), source, DocsConfig(root=root), theme=theme)
    return source / ".vitepress" / "theme"


async def _test_footer_component_wraps_theme_entry():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        directory = _footer_site(Path(raw), hook=True)
        entry = (directory / "index.ts").read_text(encoding="utf-8")
        original = (directory / "theme-entry.ts").read_text(encoding="utf-8")
        component = (directory / "footer" / "DocsFooter.vue").read_text(encoding="utf-8")
    return (
        original == "export default { enhanceApp() {} };\n"
        and 'from "./theme-entry"' in entry
        and "provideAkariComponents(context.app, { Footer: DocsFooter })" in entry
        and "akari-docs-footer" in component
    )


async def _test_footer_component_skips_theme_without_slot_hook():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        directory = _footer_site(Path(raw), hook=False)
        entry = (directory / "index.ts").read_text(encoding="utf-8")
        return (
            entry == "export default { enhanceApp() {} };\n"
            and not (directory / "theme-entry.ts").exists()
            and not (directory / "footer").exists()
        )


def _theme_config(source: Path) -> dict:
    raw = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
    start = raw.index('"themeConfig": {')
    value, _ = json.JSONDecoder().raw_decode(raw[raw.index("{", start) :])
    return value


async def _test_labels_come_from_config():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(
            root,
            {"index.md": "# 用法\n", "development.md": "# 开发\n"},
            pages=(DocPage("index.md", "用法", 0), DocPage("development.md", "开发", 20)),
            group="module",
        )
        source = root / "cache" / "docs" / "src"
        config = DocsConfig(
            root=root,
            labels={"home": "主页", "overview": "总览", "usage": "用法", "development": "开发"},
            group_titles={"module": "功能"},
        )
        generate(DocCatalog(packages=(package,)), source, config)
        raw = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
        start = raw.index('"themeConfig": {')
        theme_config, _ = json.JSONDecoder().raw_decode(raw[raw.index("{", start) :])
        native = theme_config["sidebar"]["/demo/"][0]["items"]
        index_text = (source / "index.md").read_text(encoding="utf-8")
    return native[0]["text"] == "用法" and theme_config["nav"][0]["text"] == "功能" and "## 功能" in index_text


async def _test_command_prefix_reaches_theme_config():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(
            root,
            {"index.md": '# 用法\n\n执行 <CommandInline command="module enable <模块名称>" />。\n'},
            pages=(DocPage("index.md", "用法", 0),),
        )
        source = root / "cache" / "docs" / "src"
        theme_dir = root / "theme"
        theme_dir.mkdir()
        theme = ThemeSpec(
            name="test",
            version="1.0.0",
            source="file:test",
            root=root,
            theme_dir=theme_dir,
            package_dir=root,
            vitepress_version="2.0.0-alpha.21",
            node_major=22,
            config={"theme_config_key": "akari"},
        )
        config = DocsConfig(root=root, site=DocsSiteConfig(command_prefix="!"))
        generate(DocCatalog(packages=(package,)), source, config, theme=theme)
        raw = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
        start = raw.index('"themeConfig": {')
        theme_config, _ = json.JSONDecoder().raw_decode(raw[raw.index("{", start) :])
        prefix = theme_config["akari"]["commandPrefix"]
        custom_page = (source / "demo" / "index.md").read_text(encoding="utf-8")
        plain = DocsConfig(root=root)
        generate(DocCatalog(packages=(package,)), source, plain, theme=theme)
        raw = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
        start = raw.index('"themeConfig": {')
        absent, _ = json.JSONDecoder().raw_decode(raw[raw.index("{", start) :])
        fallback_page = (source / "demo" / "index.md").read_text(encoding="utf-8")
    return (
        prefix == "!"
        and "commandPrefix" not in absent["akari"]
        and "`!module enable <模块名称>`" in custom_page
        and "`~module enable <模块名称>`" in fallback_page
    )


async def _test_locales_generate_translated_tree_and_links():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        files = {
            "index.md": "# Demo\n",
            "development.md": "# 开发\n",
            "en-US/index.md": "# Docs\n\nSee [development](development.md).\n",
            "en-US/card.png": b"\x89PNG\r\n",
        }
        pages = (
            DocPage("index.md", "概览", 0),
            DocPage("development.md", "开发", 20),
            DocPage("en-US/index.md", "Docs", 0),
        )
        package = _package(root, files, pages=pages)
        source = root / "cache" / "docs" / "src"
        config = DocsConfig(
            root=root,
            site=DocsSiteConfig(title="站"),
            locales=(
                DocsLocaleConfig(tag="zh-CN", label="简体中文"),
                DocsLocaleConfig(tag="en-US", label="English", title="Docs"),
            ),
        )
        generate(DocCatalog(packages=(package,)), source, config)
        raw_config = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
        start = raw_config.index('"locales": {')
        locales, _ = json.JSONDecoder().raw_decode(raw_config[raw_config.index("{", start) :])
        default = (source / "index.md").read_text(encoding="utf-8")
        localized = (source / "en-US" / "demo" / "index.md").read_text(encoding="utf-8")
        generated = {
            "default_page": (source / "demo" / "index.md").is_file(),
            "locale_dir_excluded": not (source / "demo" / "en-US").exists(),
            "localized_page": (source / "en-US" / "demo" / "index.md").is_file(),
            "fallback_page": (source / "en-US" / "demo" / "development.md").is_file(),
            "localized_index": (source / "en-US" / "index.md").is_file(),
            "localized_image": (source / "public" / "en-US" / "demo" / "card.png").is_file(),
        }
        translated = locales["en-US"]["themeConfig"]
    return (
        generated
        == {
            "default_page": True,
            "locale_dir_excluded": True,
            "localized_page": True,
            "fallback_page": True,
            "localized_index": True,
            "localized_image": True,
        }
        and locales["root"]["lang"] == "zh-CN"
        and locales["en-US"]["link"] == "/en-US/"
        and locales["en-US"]["label"] == "English"
        and translated["nav"][0]["link"] == "/en-US/demo/"
        and "/en-US/demo/" in translated["sidebar"]
        and default.startswith("# 站")
        and "en-US" not in default
        and localized.startswith("# Docs")
    )


async def _test_package_without_overview_uses_first_page_as_entry():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(
            root,
            {"about.md": "# about\n", "admin.md": "# admin\n"},
            pages=(DocPage("about.md", "about", 10), DocPage("admin.md", "admin", 20)),
        )
        package = replace(package, overview=False)
        source = root / "cache" / "docs" / "src"
        generate(DocCatalog(packages=(package,)), source, DocsConfig(root=root))
        config = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
        start = config.index('"themeConfig": {')
        theme_config, _ = json.JSONDecoder().raw_decode(config[config.index("{", start) :])
        home = (source / "index.md").read_text(encoding="utf-8")
        group = (source / "groups" / "module.md").read_text(encoding="utf-8")
        native = theme_config["sidebar"]["/demo/"][0]
        return (
            not (source / "demo" / "index.md").exists()
            and (source / "demo" / "about.md").is_file()
            and "[Demo](/demo/about)" in home
            and "## Demo" not in group
            and "[about](/demo/about)" in group
            and "link" not in native
            and [item["text"] for item in native["items"]] == ["about", "admin"]
            and theme_config["nav"][0]["link"] == "/demo/about"
        )


async def _test_pages_with_submenu_are_nested_in_sidebar():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(
            root,
            {
                "admin.md": "# admin\n",
                "parser_policies.md": "# parser_policies\n",
                "typo.md": "# typo\n",
            },
            pages=(
                DocPage("admin.md", "admin", 10),
                DocPage("parser_policies.md", "parser_policies", 20, submenu="钩子"),
                DocPage("typo.md", "typo", 30, submenu="钩子"),
            ),
        )
        package = replace(package, overview=False)
        source = root / "cache" / "docs" / "src"
        generate(DocCatalog(packages=(package,)), source, DocsConfig(root=root))
        config = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
        start = config.index('"themeConfig": {')
        theme_config, _ = json.JSONDecoder().raw_decode(config[config.index("{", start) :])
        native = theme_config["sidebar"]["/demo/"][0]
        items = native["items"]
    return (
        "link" not in native
        and items[0] == {"text": "admin", "link": "/demo/admin"}
        and items[1]["text"] == "钩子"
        and items[1]["collapsed"] is True
        and [item["text"] for item in items[1]["items"]] == ["parser_policies", "typo"]
        and [item["link"] for item in items[1]["items"]] == ["/demo/parser_policies", "/demo/typo"]
    )


async def _test_api_links_are_inserted_at_build_time():
    catalog = {
        "groups": [
            {
                "name": "akaribot.core.api",
                "entries": [
                    {
                        "name": "Bot",
                        "kind": "class",
                        "methods": [{"name": "post_message", "kind": "method"}],
                        "nested": [],
                    },
                    {
                        "name": "Bind",
                        "kind": "class",
                        "methods": [],
                        "nested": [
                            {
                                "name": "Bind.Module",
                                "kind": "class",
                                "methods": [{"name": "command", "kind": "method"}],
                                "nested": [],
                            }
                        ],
                    },
                ],
            }
        ]
    }
    text = "## `Bind.Module`\n### `command()`\n\n## `Bot`\n\n`post_message()`\n\n```python\n`command()`\n```\n\n[`Bot`](https://example.com)"
    result = _link_api_references(text, catalog)
    return (
        "## [`Bind.Module`](api/bind.md#bind-module)" in result
        and "### [`command()`](api/bind.md#bind-module-command)" in result
        and "[`post_message()`](api/bot.md#bot-post-message)" in result
        and "```python\n`command()`\n```" in result
        and "[`Bot`](https://example.com)" in result
    )


async def _test_generated_facts_reach_theme_config():
    facts = {
        "config": [
            {
                "table": "module_demo",
                "file": "config/module_demo.toml",
                "secret": False,
                "fields": [
                    {
                        "name": "demo_limit",
                        "type": "int",
                        "default": 3,
                        "secret": False,
                        "comment": "数量上限。",
                        "required": False,
                    }
                ],
            }
        ],
        "features": {"support_image": True},
    }
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(root, {"index.md": "# demo\n"}, pages=(DocPage("index.md", "概览", 0),))
        package = replace(package, facts=facts)
        generated = _generated_facts((package,))
        theme_config: dict[str, object] = {}
        _attach_generated(theme_config, generated, "")
    section = theme_config.get("akari") or {}
    inner = section.get("generated") or {}
    packages = inner.get("packages") or {}
    return (
        packages.get("demo") == {"facts": facts}
        and "module add" in (inner.get("cli") or {})
        and section.get("generated") is inner
    )


async def _test_generated_labels_are_copied_without_sidebar_text():
    facts = {"packages": {"demo": {"facts": {}}}}
    payload = _generated_payload(facts, {"gen_field": "字段名", "home": "首页标题"})
    only_labels = _generated_payload({}, {"gen_empty_config": "该表没有配置字段。"})
    return (
        payload["labels"] == {"gen_field": "字段名"}
        and payload["packages"] == {"demo": {"facts": {}}}
        and only_labels == {"labels": {"gen_empty_config": "该表没有配置字段。"}}
    )


async def _test_generated_labels_reach_theme_config():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(root, {"index.md": "# demo\n"}, pages=(DocPage("index.md", "概览", 0),))
        source = root / "cache" / "docs" / "src"
        config = DocsConfig(root=root, labels={"gen_field": "字段名", "home": "首页标题"})
        generate(DocCatalog(packages=(package,)), source, config)
        raw_config = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
        anchor = raw_config.rindex('"themeConfig": {')
        theme_config, _ = json.JSONDecoder().raw_decode(raw_config[raw_config.index("{", anchor) :])
    generated = theme_config["akari"]["generated"]
    labels = generated["labels"]
    return (
        labels["gen_field"] == "字段名"
        and labels["gen_missing_config"] == "未找到配置表 {table} 的生成数据。"
        and "home" not in labels
        and "module add" in generated["cli"]
    )


async def _test_generated_labels_follow_locale():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(root, {"index.md": "# demo\n"}, pages=(DocPage("index.md", "概览", 0),))
        source = root / "cache" / "docs" / "src"
        config = DocsConfig(
            root=root,
            labels={"gen_field": "字段"},
            locales=(
                DocsLocaleConfig(tag="zh-CN"),
                DocsLocaleConfig(tag="en", labels={"gen_field": "Field"}),
            ),
        )
        generate(DocCatalog(packages=(package,)), source, config)
        raw_config = (source / ".vitepress" / "config.mts").read_text(encoding="utf-8")
        theme_anchor = raw_config.rindex('"themeConfig": {')
        theme_config, _ = json.JSONDecoder().raw_decode(raw_config[raw_config.index("{", theme_anchor) :])
        locale_anchor = raw_config.index('"locales": {')
        locales, _ = json.JSONDecoder().raw_decode(raw_config[raw_config.index("{", locale_anchor) :])
    default_labels = theme_config["akari"]["generated"]["labels"]
    english = locales["en"]["themeConfig"]["akari"]["generated"]["labels"]
    return (
        default_labels["gen_field"] == "字段"
        and english["gen_field"] == "Field"
        and english["gen_missing_config"] == default_labels["gen_missing_config"]
    )


async def _test_pixel_preview_assets_and_decoupled_themes():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        runtime = root / "pixel_runtime.zip"
        worker = root / "pyodide-worker.js"
        runtime.write_bytes(b"PK\x03\x04demo")
        worker.write_text("self.onmessage = () => {};\n", encoding="utf-8")
        package = _package(
            root,
            {"index.md": "# 品牌\n", "pixel-preview.md": "# 像素动画预览\n\n<PixelPreview />\n"},
            key="assets-brand",
            group="asset",
            pages=(DocPage("index.md", "概览", 0), DocPage("pixel-preview.md", "像素动画预览", 20)),
            pixel_runtime=str(runtime),
            pixel_worker=str(worker),
            brand=True,
        )
        source = root / "cache" / "docs" / "src"
        config = DocsConfig(root=root, site=DocsSiteConfig(pyodide_url="https://mirror.example.test/pyodide/"))
        generate(DocCatalog(packages=(package,)), source, config)
        bundled_cfg = _theme_config(source)
        bundled_entry = (source / ".vitepress" / "theme" / "index.ts").read_text(encoding="utf-8")
        bundled_files = (
            (source / "public" / "pixel-preview" / "pixel_runtime.zip").is_file()
            and (source / "public" / "pixel-preview" / "pyodide-worker.js").is_file()
            and (source / ".vitepress" / "theme" / "components" / "PixelPreview.vue").is_file()
            and (source / ".vitepress" / "theme" / "components" / "pixelPreview.ts").is_file()
            and not (source / ".vitepress" / "theme" / "pixel").exists()
        )

        theme_dir = root / "ext-theme"
        _write(
            theme_dir,
            {
                "index.ts": "export default { enhanceApp() {} };\n",
                "composables/useAkariConfig.ts": "export {};\n",
            },
        )
        external = ThemeSpec(
            name="external",
            version="1.0.0",
            source="file:ext",
            root=root,
            theme_dir=theme_dir,
            package_dir=root,
            vitepress_version="2.0.0-alpha.21",
            node_major=22,
            config={"theme_config_key": "akari"},
        )
        generate(DocCatalog(packages=(package,)), source, config, theme=external)
        external_cfg = _theme_config(source)
        external_entry = (source / ".vitepress" / "theme" / "index.ts").read_text(encoding="utf-8")
        external_files = (
            (source / "public" / "pixel-preview" / "pixel_runtime.zip").is_file()
            and (source / "public" / "pixel-preview" / "pyodide-worker.js").is_file()
            and not (source / ".vitepress" / "theme" / "pixel").exists()
        )

        plain = _package(root, {"index.md": "# 普通包\n"}, key="plain", pages=(DocPage("index.md", "概览", 0),))
        generate(DocCatalog(packages=(plain,)), source, DocsConfig(root=root))
        plain_cfg = _theme_config(source)
        plain_absent = not (source / "public" / "pixel-preview").exists()

    expected = {
        "runtime": "/pixel-preview/pixel_runtime.zip",
        "worker": "/pixel-preview/pyodide-worker.js",
        "pyodideUrl": "https://mirror.example.test/pyodide/",
    }
    return (
        bundled_files
        and external_files
        and plain_absent
        and bundled_cfg["akari"]["pixelPreview"] == expected
        and external_cfg["akari"]["pixelPreview"] == expected
        and "pixelPreview" not in (plain_cfg.get("akari") or {})
        and 'app.component("PixelPreview", PixelPreview)' in bundled_entry
        and "PixelPreview" not in external_entry
    )


async def _test_inline_include_examples_are_escaped():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        package = _package(
            root,
            {
                "index.md": (
                    "# CLI\n\n"
                    "说明：`<!-- @include: @/_snippets/<文件名>.md -->` 与普通 `code`。\n\n"
                    "<!-- @include: @/_snippets/real.md -->\n\n"
                    "```md\n"
                    "<!-- @include: @/_snippets/in-fence.md -->\n"
                    "```\n"
                )
            },
            pages=(DocPage("index.md", "概览", 0),),
        )
        source = root / "cache" / "docs" / "src"
        generate(DocCatalog(packages=(package,)), source, _docs(root))
        rendered = (source / "demo" / "index.md").read_text(encoding="utf-8")
    return (
        "<code>&lt;!-- @include: @/_snippets/&lt;文件名&gt;.md --&gt;</code>" in rendered
        and "与普通 `code`。" in rendered
        and "\n<!-- @include: @/_snippets/real.md -->\n" in rendered
        and "```md\n<!-- @include: @/_snippets/in-fence.md -->\n```" in rendered
    )


async def _test_chat_i18n_and_generated_datasets_in_generate():
    with TemporaryDirectory(prefix="akari-docs-gen-") as raw:
        root = Path(raw)
        pkg_root = root / "pkg-demo"
        doc_path = pkg_root / "docs"
        locales_dir = pkg_root / "locales"
        _write(
            doc_path,
            {
                "index.md": (
                    "# Demo\n\n"
                    "<ModuleAlias />\n\n"
                    "<ModuleData />\n\n"
                    '<ChatExample scope="qq.group" :messages="['
                    "{ role: 'user', text: '~hi' },"
                    "{ role: 'bot', key: 'demo.reply', params: { user: '小可' } }"
                    ']" />\n'
                )
            },
        )
        _write(locales_dir, {"zh_cn.json": json.dumps({"demo.reply": "你好 ${user}，欢迎来到{TERM:target}。"})})
        core_root = root / "pkg-core"
        core_docs = core_root / "docs"
        _write(core_docs, {"index.md": "# Core\n"})
        _write(
            core_root / "locales",
            {
                "zh_cn.json": json.dumps({"core.hi": "核心"}),
                "terms/zh_cn.json": json.dumps({"target": "场景", "target.qq.group": "群聊"}),
            },
        )
        demo_facts = {
            "manifest": {"owned_tables": ["module_demo_info"], "provides_modules": ["demo", "demo_ext"]},
            "aliases": ["d"],
        }
        core_facts = {
            "core_enums": {
                "hook_points": {
                    "columns": [{"key": "name", "label": "阶段", "code": True}],
                    "rows": [{"name": "pre_parse"}, {"name": "post_parse"}],
                    "labelKey": "name",
                    "codeLabel": True,
                }
            }
        }
        core_pkg = DocPackage(
            key="core",
            group="core",
            dist="akari-bot-core",
            name="core",
            version="1.0.0",
            title="核心",
            summary="核心运行时",
            doc_path=core_docs,
            pages=(DocPage("index.md", "概览", 0),),
            facts=core_facts,
            languages={"zh_cn": "简体中文", "en_us": "English"},
        )
        demo_pkg = DocPackage(
            key="module-demo",
            group="module",
            dist="akari-bot-module-demo",
            name="demo",
            version="1.0.0",
            title="Demo",
            summary="示例模块",
            doc_path=doc_path,
            pages=(DocPage("index.md", "概览", 0),),
            facts=demo_facts,
        )
        source = root / "cache" / "docs" / "src"
        warnings: list[str] = []
        theme_dir = root / "ext-theme"
        _write(
            theme_dir,
            {
                "index.ts": "export default { enhanceApp() {} };\n",
                "composables/useAkariConfig.ts": "export {};\n",
            },
        )
        external = ThemeSpec(
            name="external",
            version="1.0.0",
            source="file:ext",
            root=root,
            theme_dir=theme_dir,
            package_dir=root,
            vitepress_version="2.0.0-alpha.21",
            node_major=22,
            config={"theme_config_key": "akari"},
        )
        generate(DocCatalog(packages=(core_pkg, demo_pkg)), source, _docs(root), theme=external, warnings=warnings)
        rendered_md = (source / "module-demo" / "index.md").read_text(encoding="utf-8")
        generated_cfg = _theme_config(source)["akari"]["generated"]
        copied_components = all(
            (source / ".vitepress" / "theme" / "generated" / name).is_file()
            for name in ("DocMetric.vue", "PackageCatalog.vue", "CliCommandList.vue", "FactList.vue", "generated.ts")
        )
    metrics = generated_cfg["metrics"]
    facts_map = generated_cfg["facts"]
    catalog_map = generated_cfg["catalog"]
    cli_groups = generated_cfg["cliGroups"]
    return (
        warnings == []
        and copied_components
        and '<ModuleAlias names="d" />' in rendered_md
        and '<ModuleData tables="module_demo_info" />' in rendered_md
        and "你好 小可，欢迎来到群聊。" in rendered_md
        and metrics["packages"] == 2
        and metrics["modules"] == 1
        and metrics["languages"] == 2
        and metrics["core.hook_points"] == 2
        and metrics["tui.pages"] >= 12
        and "core.hook_points" in facts_map
        and "cli.env_vars" in facts_map
        and catalog_map["packages"]["demo"]["provides"] == ["demo", "demo_ext"]
        and catalog_map["packages"]["akari-bot-module-demo"]["key"] == "module-demo"
        and "docs" in cli_groups
        and "*" in cli_groups
    )


@func_case
async def test_docs_generator(tester: Tester):
    """cli.docs_engine.generator 站点生成与路径约束测试"""
    await tester.test(_test_generate_site_layout, "生成索引、分组、侧边栏与页面副本")
    await tester.test(_test_base_env_override, "环境变量覆盖 base")
    await tester.test(_test_generate_rejects_source_outside_cache, "拒绝 cache/docs 之外的源目录")
    await tester.test(_test_rebuild_clears_read_only_directories, "重建时清空只读的原有构建目录")
    await tester.test(_test_generate_rejects_symlink_escape, "拒绝符号链接逃逸")
    await tester.test(_test_package_without_pages_gets_placeholder, "无页面时生成占位首页")
    await tester.test(_test_unsafe_package_key_is_rejected, "拒绝包含路径片段的包 key")
    await tester.test(_test_cross_package_links_are_rewritten, "跨包相对链接转换为站点 URL")
    await tester.test(_test_module_meta_is_injected_from_doc_toml, "docs.toml 元数据注入模块属性卡")
    await tester.test(_test_package_without_meta_has_no_component, "无元数据的包跳过注入属性卡")
    await tester.test(_test_module_categories_and_parallel_tabs, "模块分类、分类图标与同级页面侧边栏")
    await tester.test(_test_dependencies_reach_theme_config, "包依赖写入主题配置并同时按 key 与分发名索引")
    await tester.test(_test_site_branding_home_and_group_icons, "站点 Logo、favicon、首页与顶层图标")
    await tester.test(_test_bundled_theme_color_injects_css, "内置主题注入主题色变量")
    await tester.test(_test_external_theme_config, "外部主题生成 head、markdown 与侧边栏配置")
    await tester.test(_test_webp_conversion_defaults_and_override, "WebP 转换默认启用，实例配置可停用")
    await tester.test(_test_labels_come_from_config, "侧边栏与导航文案读取自配置")
    await tester.test(_test_command_prefix_reaches_theme_config, "命令前缀写入主题配置，缺失时省略该字段")
    await tester.test(_test_site_favicon_and_logo_defaults, "站点图标使用内置素材，品牌标志支持内置回退")
    await tester.test(_test_chat_avatar_from_package_and_favicon, "对话头像使用包声明，缺少时回退至内置资源")
    await tester.test(_test_brand_package_slots_and_fallback, "品牌包的 5 个插槽与内置回退")
    await tester.test(_test_footer_about_defaults, "页脚关于区块使用默认文案，配图使用角色立绘")
    await tester.test(_test_footer_image_and_icons_are_published, "页脚配图与自定义图标复制至站点 public")
    await tester.test(_test_footer_disabled_hides_about, "停用页脚关于区块时仅保留底部文案")
    await tester.test(_test_footer_component_wraps_theme_entry, "站点主题入口保留模板主题并替换页脚插槽")
    await tester.test(_test_footer_component_skips_theme_without_slot_hook, "主题缺少插槽钩子时保持模板主题原样")
    await tester.test(_test_locales_generate_translated_tree_and_links, "多语言生成独立目录、回退页与包含前缀的链接")
    await tester.test(_test_package_without_overview_uses_first_page_as_entry, "无概览页的包以第一页作为入口")
    await tester.test(_test_pages_with_submenu_are_nested_in_sidebar, "页面按 submenu 归入侧边栏子菜单")
    await tester.test(_test_api_links_are_inserted_at_build_time, "正文 API 名称在构建阶段自动链接至导出清单")
    await tester.test(_test_generated_facts_reach_theme_config, "生成的结构化数据按包包裹后写入主题配置")
    await tester.test(_test_generated_labels_are_copied_without_sidebar_text, "组件文案按前缀并入生成数据")
    await tester.test(_test_generated_labels_reach_theme_config, "组件文案写入主题配置，常规界面文案与组件文案分离")
    await tester.test(_test_generated_labels_follow_locale, "组件文案按语言各自覆盖")
    await tester.test(_test_pixel_preview_assets_and_decoupled_themes, "像素预览运行时发布与双主题独立注册")
    await tester.test(
        _test_inline_include_examples_are_escaped, "将行内代码中的 @include 示例转换为 HTML 代码标签，保留真实片段引入"
    )
    await tester.test(
        _test_chat_i18n_and_generated_datasets_in_generate,
        "构建阶段展开 ChatExample、注入模块属性并输出统计与清单",
    )
    return tester
