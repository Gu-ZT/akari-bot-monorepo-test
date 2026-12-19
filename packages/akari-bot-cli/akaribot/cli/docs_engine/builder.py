"""构建编排流程，依次执行目录采集、配置读取、工具链检查、站点生成与 VitePress 构建。

构建校验信息包含所选文档内容、模板版本、VitePress 版本与基础路径。校验信息未变且构建产物仍存在时直接复用，
避免每次预览均重复完整构建。
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Callable, Sequence

from akaribot.cli import i18n

from .catalog import load_catalog
from .chat_i18n import locale_files_for_package
from .config import DocsConfig, load_config, site_asset_path
from .generator import (
    collect_files,
    footer_digest,
    generate,
    generated_components_digest,
    home_digest,
    snippets_digest,
)
from .model import BuildResult, DocCatalog, DocsError, doc_meta_paths
from .state import load_state, save_build_state
from .theme import ThemeSpec, bundled_theme, resolve_theme
from .toolchain import LogSink, detect, ensure_toolchain, run_build

Reporter = Callable[[str], None]


def build(
    instance: Any,
    keys: Sequence[str] | None = None,
    force: bool = False,
    offline: bool = False,
    reporter: Reporter | None = None,
    log: LogSink | None = None,
) -> BuildResult:
    """构建实例的文档站点。

    :param instance: 包含 ``root`` 与 ``run_core_capture`` 属性的实例。
    :param keys: 仅构建指定的包，``None`` 表示构建全部包。
    :param force: 设为 ``True`` 时忽略构建校验信息与既有构建产物，强制重新构建。
    :param offline: 设为 ``True`` 时跳过在线安装 Node 依赖。
    :param reporter: 阶段回调函数，参数为 ``toolchain`` / ``generate`` / ``build`` / ``done``。
    :param log: 子进程输出行的回调函数，用于接收依赖安装与 VitePress 构建日志。
    :return: 构建结果。
    :raises DocsError: 目录过滤失败、工具链不可用或构建失败。
    """
    started = time.monotonic()
    notify = reporter or _ignore
    config = load_config(instance)
    catalog = load_catalog(instance, labels=config.labels, locales=[locale.tag for locale in config.locales])
    full_catalog = catalog
    if keys:
        catalog = catalog.select(keys)
    theme = resolve_theme(config)
    out_dir = config.out_dir
    fingerprint = fingerprint_catalog(catalog, config, theme)

    previous = (load_state(instance).get("build") or {}).get("fingerprint")
    if not force and previous == fingerprint and (out_dir / "index.html").is_file():
        return BuildResult(
            out_dir=out_dir,
            packages=catalog.keys(),
            fingerprint=fingerprint,
            reused=True,
            duration_ms=_elapsed_ms(started),
        )

    toolchain = detect(theme.node_major)
    if not toolchain.ready:
        raise DocsError("cli.docs.error.toolchain_missing", detail=toolchain.detail)

    notify("toolchain")
    cache_dir = Path(instance.root) / "cache"
    docs_dir = ensure_toolchain(cache_dir, offline=offline, theme=theme, log=log)
    notify("generate")
    src_dir = config.cache_docs_dir / "src"
    warnings: list[str] = []
    generate(catalog, src_dir, config, theme=theme, link_packages=full_catalog.packages, warnings=warnings)
    if log is not None:
        for item in warnings:
            log(f"[warn] {item}")
    notify("build")
    output = run_build(docs_dir, src_dir, out_dir, log=log)
    if not (out_dir / "index.html").is_file():
        raise DocsError(
            "cli.docs.error.build_failed",
            reason=i18n.t("cli.docs.reason.index_missing"),
            path=str(out_dir),
        )
    save_build_state(
        instance,
        fingerprint=fingerprint,
        packages=catalog.keys(),
        out_dir=out_dir,
        base=config.base,
    )
    notify("done")
    return BuildResult(
        out_dir=out_dir,
        packages=catalog.keys(),
        fingerprint=fingerprint,
        reused=False,
        duration_ms=_elapsed_ms(started),
        log=output,
    )


def fingerprint_catalog(catalog: DocCatalog, config: DocsConfig, theme: ThemeSpec | None = None) -> str:
    """计算构建校验信息。

    文档文件按内容参与摘要，因此修改页面、增删图片、切换主题或调整基础路径均会触发重新构建。
    """
    spec = theme or bundled_theme()
    digest = hashlib.sha256()
    head = {
        "schema": 1,
        "theme": spec.name,
        "theme_version": spec.version,
        "theme_digest": spec.digest,
        "home_digest": home_digest(),
        "footer_digest": footer_digest(),
        "snippets_digest": snippets_digest(),
        "generated_components_digest": generated_components_digest(),
        "vitepress": spec.vitepress_version,
        "base": config.base,
        "command_prefix": config.site.command_prefix,
        "pyodide_url": config.pyodide_url,
        "title": config.site.title,
        "lang": config.site.lang,
        "locales": [
            {
                "tag": locale.tag,
                "label": locale.label,
                "title": locale.title,
                "labels": dict(sorted(locale.labels.items())),
                "group_titles": dict(sorted(locale.group_titles.items())),
            }
            for locale in config.locales
        ],
        "logo": config.site.logo,
        "logo_dark": config.site.logo_dark,
        "avatar": config.site.avatar,
        "character": config.site.character,
        "credits": config.site.credits,
        "favicon": config.site.favicon,
        "labels": dict(sorted(config.labels.items())),
        "group_titles": dict(sorted(config.group_titles.items())),
        "icons": dict(sorted(config.icons.items())),
        "category_icons": dict(sorted(config.category_icons.items())),
        "assets": dict(sorted(config.assets.items())),
        "theme_color": config.theme.color,
    }
    digest.update(json.dumps(head, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    for field in ("logo", "logo_dark", "avatar", "character", "credits", "favicon"):
        asset = site_asset_path(config.root, getattr(config.site, field))
        if asset is not None:
            digest.update(f"site-asset\0{field}\0{asset.name}\n".encode("utf-8"))
            digest.update(_file_digest(asset))
    for package in sorted(catalog.packages, key=lambda item: item.key):
        digest.update(f"package\0{package.key}\0{package.version}\0{package.title}\n".encode("utf-8"))
        for meta_path in doc_meta_paths(package.doc_path):
            digest.update(b"meta\0")
            digest.update(_file_digest(meta_path))
        for field in ("logo", "logo_dark", "avatar", "character", "credits", "pixel_runtime", "pixel_worker"):
            value = str(getattr(package, field, "") or "")
            if not value:
                continue
            asset_path = Path(value)
            digest.update(f"{field}\0{value}\0".encode("utf-8"))
            if asset_path.is_file():
                digest.update(_file_digest(asset_path))
        for relative, path in collect_files(package.doc_path):
            digest.update(f"file\0{relative}\0".encode("utf-8"))
            digest.update(_file_digest(path))
        locales_root = Path(package.doc_path).expanduser().resolve().parent / "locales"
        for locale_path in locale_files_for_package(package.doc_path):
            relative_locale = locale_path.resolve().relative_to(locales_root).as_posix()
            digest.update(f"locale\0{relative_locale}\0".encode("utf-8"))
            digest.update(_file_digest(locale_path))
    return digest.hexdigest()


def _file_digest(path: Path) -> bytes:
    try:
        with path.open("rb") as handle:
            return hashlib.file_digest(handle, "sha256").digest()
    except OSError as exc:
        raise DocsError("cli.docs.error.missing_page", path=str(path), reason=str(exc)) from exc


def _elapsed_ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _ignore(_: str) -> None:
    return None
