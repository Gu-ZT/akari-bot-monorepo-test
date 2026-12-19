"""``akaribot.cli.docs_engine.theme`` 的主题清单解析、外部模板与内置回退测试。"""

import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from akaribot.cli.docs_engine.config import DocsConfig, DocsThemeConfig, default_labels
from akaribot.cli.docs_engine.model import DocsError
from akaribot.cli.docs_engine.theme import (
    BUNDLED_SOURCE,
    TEMPLATE_DIR,
    THEME_ENV,
    bundled_theme,
    resolve_theme,
)
from akaribot.testing import Tester, func_case


def _external(root: Path, name: str = "akari-bot-docs-template") -> Path:
    theme_root = root / name
    theme_dir = theme_root / "docs/.vitepress/theme"
    theme_dir.mkdir(parents=True)
    (theme_dir / "index.ts").write_text("export default {}\n", encoding="utf-8")
    (theme_root / "docs-theme.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "name": "akari-docs",
                "version": "1.2.3",
                "theme_dir": "docs/.vitepress/theme",
                "vitepress": "2.0.0-alpha.21",
                "node": ">=22.12.0",
                "install_mode": "install",
                "dependencies": {"vitepress": "2.0.0-alpha.21", "vue": "^3.5.43"},
                "config": {"theme_config_key": "akari"},
            }
        ),
        encoding="utf-8",
    )
    return theme_root


async def _test_theme_digest_tracks_content_changes():
    with TemporaryDirectory(prefix="akari-docs-theme-") as raw:
        root = Path(raw)
        external = _external(root)
        package = external / "package.json"
        lock = external / "package-lock.json"
        package.write_text('{"name": "theme"}\n', encoding="utf-8")
        lock.write_text('{"lockfileVersion": 3}\n', encoding="utf-8")
        config = DocsConfig(root=root, theme=DocsThemeConfig(source=f"file:{external}"))
        first = resolve_theme(config).digest

        source = external / "docs/.vitepress/theme/index.ts"
        original_source = source.read_text(encoding="utf-8")
        source_stat = source.stat()
        changed_source = original_source.replace("export default {}", "export default []")
        assert len(changed_source) == len(original_source)
        source.write_text(changed_source, encoding="utf-8")
        os.utime(source, ns=(source_stat.st_atime_ns, source_stat.st_mtime_ns))
        second = resolve_theme(config).digest

        source.write_text(original_source, encoding="utf-8")
        os.utime(source, ns=(source_stat.st_atime_ns, source_stat.st_mtime_ns))
        original_lock = lock.read_text(encoding="utf-8")
        lock_stat = lock.stat()
        lock.write_text(original_lock.replace("3", "2"), encoding="utf-8")
        os.utime(lock, ns=(lock_stat.st_atime_ns, lock_stat.st_mtime_ns))
        third = resolve_theme(config).digest
    return first != second and first != third


async def _test_bundled_theme():
    theme = bundled_theme()
    return (
        theme.name == "bundled"
        and theme.source == BUNDLED_SOURCE
        and theme.theme_dir == TEMPLATE_DIR / "theme"
        and theme.vitepress_version == "1.6.4"
        and theme.node_major == 18
        and theme.install_mode == "ci"
        and theme.config.get("search") == {"provider": "local"}
    )


async def _test_file_theme():
    with TemporaryDirectory(prefix="akari-docs-theme-") as raw:
        root = Path(raw)
        external = _external(root)
        config = DocsConfig(root=root, theme=DocsThemeConfig(source=f"file:{external}"))
        theme = resolve_theme(config)
    return (
        theme.name == "akari-docs"
        and theme.version == "1.2.3"
        and theme.vitepress_version == "2.0.0-alpha.21"
        and theme.node_major == 22
        and theme.install_mode == "install"
        and theme.dependencies["vitepress"] == "2.0.0-alpha.21"
        and theme.config["theme_config_key"] == "akari"
    )


async def _test_auto_theme_in_instance():
    with TemporaryDirectory(prefix="akari-docs-theme-") as raw:
        root = Path(raw)
        external = _external(root)
        theme = resolve_theme(DocsConfig(root=root))
    return theme.source == f"auto:{external}" and theme.name == "akari-docs"


async def _test_environment_overrides_source():
    with TemporaryDirectory(prefix="akari-docs-theme-") as raw:
        root = Path(raw)
        external = _external(root)
        config = DocsConfig(root=root, theme=DocsThemeConfig(source="bundled"))
        theme = resolve_theme(config, environ={THEME_ENV: f"file:{external}"})
    return theme.name == "akari-docs"


async def _test_missing_theme_is_reported():
    with TemporaryDirectory(prefix="akari-docs-theme-") as raw:
        root = Path(raw)
        config = DocsConfig(root=root, theme=DocsThemeConfig(source="file:missing"))
        try:
            resolve_theme(config)
        except DocsError as exc:
            error = (str(exc), exc.params.get("source"))
        else:
            error = ("", "")
    return error == ("cli.docs.error.theme_missing", "file:missing")


async def _test_unsupported_source_is_reported():
    with TemporaryDirectory(prefix="akari-docs-theme-") as raw:
        root = Path(raw)
        config = DocsConfig(root=root, theme=DocsThemeConfig(source="npm:other-theme"))
        try:
            resolve_theme(config)
        except DocsError as exc:
            error = (str(exc), exc.params.get("source"))
        else:
            error = ("", "")
    return error == ("cli.docs.error.theme_unsupported", "npm:other-theme")


async def _test_bundled_generated_components_take_text_from_labels():
    components = TEMPLATE_DIR / "theme" / "components"
    defaults = default_labels()
    keys: set[str] = set()
    offenders: list[str] = []
    for name in (
        "ModuleConfig.vue",
        "ModuleData.vue",
        "ModuleAlias.vue",
        "ModuleConfigFields.vue",
        "AdapterCapabilities.vue",
        "CliCommandOptions.vue",
    ):
        text = (components / name).read_text(encoding="utf-8")
        if "<template>" not in text:
            offenders.append(name)
            continue
        template = text.split("<template>", 1)[1].split("</template>", 1)[0]
        if any("\u4e00" <= char <= "\u9fff" for char in template):
            offenders.append(name)
        keys.update(re.findall(r'label\("(gen_[a-z_]+)"', text))
    return not offenders and bool(keys) and keys <= set(defaults)


async def _test_external_theme_supplements_typescript_dependency():
    with TemporaryDirectory(prefix="akari-docs-theme-") as raw:
        root = Path(raw)
        with_pkg = _external(root, name="with-pkg")
        (with_pkg / "package.json").write_text(
            json.dumps({"name": "with-pkg", "devDependencies": {"typescript": "5.9.3"}}),
            encoding="utf-8",
        )
        from_pkg = resolve_theme(DocsConfig(root=root, theme=DocsThemeConfig(source=f"file:{with_pkg}")))

        with_vue = _external(root, name="with-vue")
        (with_vue / "docs/.vitepress/theme/ModuleConfig.vue").write_text(
            '<script setup lang="ts">\nconst props = defineProps<ConfigFacts>();\n</script>\n',
            encoding="utf-8",
        )
        from_vue = resolve_theme(DocsConfig(root=root, theme=DocsThemeConfig(source=f"file:{with_vue}")))

        plain = _external(root, name="plain")
        without_ts = resolve_theme(DocsConfig(root=root, theme=DocsThemeConfig(source=f"file:{plain}")))
    return (
        from_pkg.dependencies.get("typescript") == "5.9.3"
        and from_vue.dependencies.get("typescript") == "^5.9.0"
        and "typescript" not in without_ts.dependencies
    )


@func_case
async def test_docs_theme(tester: Tester):
    """cli.docs_engine.theme 内置回退、外部模板与来源校验测试"""
    await tester.test(_test_bundled_theme, "内置主题清单")
    await tester.test(_test_theme_digest_tracks_content_changes, "mtime 与文件大小相同时内容变化仍更新主题摘要")
    await tester.test(_test_file_theme, "file 来源读取外部模板")
    await tester.test(_test_auto_theme_in_instance, "auto 在实例根目录发现模板")
    await tester.test(_test_environment_overrides_source, "环境变量覆盖主题来源")
    await tester.test(_test_missing_theme_is_reported, "缺失主题时抛出异常")
    await tester.test(_test_unsupported_source_is_reported, "不支持的主题来源抛出异常")
    await tester.test(_test_bundled_generated_components_take_text_from_labels, "生成组件文案读取自 labels")
    await tester.test(
        _test_external_theme_supplements_typescript_dependency, "外部主题清单缺少 typescript 时自动补齐依赖"
    )
    return tester
