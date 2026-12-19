"""文档引擎的数据类型。

目录、配置与构建结果均为不可变记录，生成器与构建器仅读取这些记录，缓存键也由这些字段推导。
"""

from __future__ import annotations

import json
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

DEFAULT_ORDER = 500
DOC_META_GLOBAL_DIR = Path("config") / "global"
DOC_META_GLOBAL_FILES = (DOC_META_GLOBAL_DIR / "docs.global.toml", DOC_META_GLOBAL_DIR / "docs.global.json")
DOC_META_USER_FILES = (Path("config") / "docs.toml", Path("config") / "docs.json")
DOC_META_LEGACY_FILES = (Path("doc.toml"), Path("doc.json"))


def _existing(doc_path: Path, paths: Iterable[Path]) -> tuple[Path, ...]:
    return tuple(path for path in (doc_path / item for item in paths) if path.is_file())


def doc_meta_paths(doc_path: Path) -> tuple[Path, ...]:
    """返回参与合并的文档元数据文件列表，按全局默认层、用户覆盖层、文档根目录兼容文件的顺序排列。"""
    global_files = _existing(doc_path, DOC_META_GLOBAL_FILES)
    user_files = _existing(doc_path, DOC_META_USER_FILES)
    if global_files or user_files:
        return global_files + user_files
    return _existing(doc_path, DOC_META_LEGACY_FILES)


def doc_meta_path(doc_path: Path) -> Path:
    """返回用于文件校验与提示的元数据文件，文件不存在时返回全局默认路径。"""
    paths = doc_meta_paths(doc_path)
    if paths:
        return paths[-1]
    return doc_path / DOC_META_GLOBAL_FILES[0]


def _read_file(path: Path) -> Mapping[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        payload = json.loads(text)
    else:
        payload = tomllib.loads(text)
    return payload if isinstance(payload, Mapping) else {}


def _merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        current = merged.get(key)
        if isinstance(current, Mapping) and isinstance(value, Mapping):
            merged[key] = _merge(current, value)
        else:
            merged[key] = value
    return merged


def read_doc_meta(doc_path: Path) -> Mapping[str, Any]:
    """读取并合并全局默认层与用户覆盖层配置，解析失败时跳过对应文件。"""
    merged: dict[str, Any] = {}
    for path in doc_meta_paths(doc_path):
        try:
            payload = _read_file(path)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, tomllib.TOMLDecodeError):
            continue
        merged = _merge(merged, payload)
    return merged


class DocsError(Exception):
    """面向用户的文档引擎异常。

    :param key: 本地化键，由命令层渲染为文案。
    :param params: 文案插值参数。
    """

    def __init__(self, key: str, /, **params: Any) -> None:
        super().__init__(key)
        self.key = key
        self.params: dict[str, Any] = params

    def __str__(self) -> str:
        return self.key


@dataclass(frozen=True)
class DocPage:
    """一个文档页面。

    :param path: 相对包文档目录的路径，以 ``.md`` 结尾。
    :param title: 在侧边栏与索引中显示的标题。
    :param order: 排序权重，从小到大。
    :param description: 简短说明，可为空字符串。
    :param submenu: 侧边栏子菜单名称，空字符串表示直接列在包下。
    """

    path: str
    title: str
    order: int = DEFAULT_ORDER
    description: str = ""
    submenu: str = ""


@dataclass(frozen=True)
class DocPackage:
    """一个提供文档的已安装包。

    :param key: URL 与目录名使用的唯一简称。
    :param group: 分组名称，控制所属导航分组与分组页面。
    :param dist: 分发名。
    :param name: 包简称。
    :param version: 已安装版本。
    :param dependencies: 运行时依赖约束，来自包元数据。
    :param title: 展示标题。
    :param summary: 包简介。
    :param doc_path: 包内文档目录。
    :param facts: 该包在构建阶段采集的结构化数据，供文档组件按需渲染。
    :param logo: 该包声明供文档站点使用的日间标志文件，未声明时为空字符串。
    :param logo_dark: 该包声明供文档站点使用的夜间标志文件，未声明时为空字符串。
    :param avatar: 该包声明供对话示例使用的机器人头像，未声明时为空字符串。
    :param character: 该包声明的角色立绘，未声明时为空字符串。
    :param credits: 该包声明的制作人员名单文件，未声明时为空字符串。
    :param pixel_runtime: 该包声明的像素动画浏览器运行时压缩包，未声明时为空字符串。
    :param pixel_worker: 该包声明的像素动画浏览器 Worker 脚本，未声明时为空字符串。
    :param brand: 是否为品牌资源提供方，构建时仅使用第一个提供方。
    :param pages: 页面清单。
    :param order: 排序权重，从小到大。
    :param editable: 是否为可编辑安装。
    :param category: 侧边栏分类，空字符串表示不分类。
    :param category_order: 分类在侧边栏中的排序权重，从小到大。
    :param overview: 是否生成包级概览页。为 ``False`` 时包仅作为页面容器。
    """

    key: str
    group: str
    dist: str
    name: str
    version: str
    title: str
    summary: str
    doc_path: Path
    pages: tuple[DocPage, ...]
    dependencies: tuple[str, ...] = ()
    languages: tuple[tuple[str, str], ...] = ()
    api_catalog: Mapping[str, Any] = field(default_factory=dict)
    facts: dict[str, Any] = field(default_factory=dict)
    logo: str = ""
    logo_dark: str = ""
    avatar: str = ""
    character: str = ""
    credits: str = ""
    pixel_runtime: str = ""
    pixel_worker: str = ""
    brand: bool = False
    order: int = DEFAULT_ORDER
    editable: bool = False
    category: str = ""
    category_order: int = DEFAULT_ORDER
    overview: bool = True


@dataclass(frozen=True)
class DocCatalog:
    """一次文档构建可用的全部包。

    :param packages: 已排序的包清单。
    :param warnings: 目录构建期间的回退说明，供命令层原样展示。
    """

    packages: tuple[DocPackage, ...]
    warnings: tuple[str, ...] = ()

    def keys(self) -> tuple[str, ...]:
        """返回全部包的 key，顺序与 :attr:`packages` 一致。"""
        return tuple(package.key for package in self.packages)

    def select(self, keys: Sequence[str] | None) -> DocCatalog:
        """按 key 过滤目录，保持目录原有顺序。

        :param keys: 需要的 key。``None`` 或空序列表示全选。
        :return: 过滤后的目录，警告原样保留。
        :raises DocsError: ``keys`` 包含目录中不存在的 key。
        """
        if not keys:
            return self
        wanted = [str(key).strip() for key in keys if str(key).strip()]
        known = {package.key for package in self.packages}
        missing = [key for key in wanted if key not in known]
        if missing:
            raise DocsError("cli.docs.error.unknown_key", key=missing[0], keys=", ".join(missing))
        selected = set(wanted)
        return DocCatalog(
            packages=tuple(package for package in self.packages if package.key in selected), warnings=self.warnings
        )


@dataclass(frozen=True)
class ToolchainInfo:
    """Node 与 npm 的检测结果。

    :param node: node 可执行文件路径，未找到时为空字符串。
    :param npm: npm 可执行文件路径，未找到时为空字符串。
    :param node_version: node 版本，未找到时为空字符串。
    :param npm_version: npm 版本，未找到时为空字符串。
    :param ready: 是否满足构建要求。
    :param detail: 版本摘要或不可用的原因。
    """

    node: str
    npm: str
    node_version: str
    npm_version: str
    ready: bool
    detail: str = ""


@dataclass(frozen=True)
class BuildResult:
    """一次构建的结果。

    :param out_dir: 站点输出目录。
    :param packages: 参与构建的包 key。
    :param fingerprint: 构建校验信息，校验信息相同时直接复用既有构建产物。
    :param reused: 是否复用了上一次构建产物。
    :param duration_ms: 本次构建耗时（单位为毫秒）。
    :param log: 构建器输出尾部，复用时为空字符串。
    """

    out_dir: Path
    packages: tuple[str, ...]
    fingerprint: str
    reused: bool
    duration_ms: int
    log: str = ""


def page_url(key: str, path: str) -> str:
    """将包内页面路径转换为站点 URL。

    站点启用 ``cleanUrls``，页面文件 ``a.md`` 对应 ``/a``，``index.md`` 对应包的目录首页。
    """
    normalized = path.replace("\\", "/").strip("/")
    if normalized == "index.md":
        return f"/{key}/"
    if normalized.endswith("/index.md"):
        return f"/{key}/{normalized[: -len('/index.md')]}/"
    stem = normalized[:-3] if normalized.endswith(".md") else normalized
    return f"/{key}/{stem}"


def as_mapping(value: Any) -> Mapping[str, Any]:
    """将任意 JSON 值转换为映射，非映射类型返回空字典。"""
    return value if isinstance(value, Mapping) else {}
