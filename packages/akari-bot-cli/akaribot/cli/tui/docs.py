"""文档页，提供文档包浏览、构建、预览与部署功能。

数据通过 :class:`DocsSource` 读取，写入操作通过 ``akaribot docs ...`` 子进程执行。
预览服务以子进程形式运行，离开页面、卸载或退出时终止。
"""

from __future__ import annotations

import asyncio
import atexit
import json
import time
import weakref
import webbrowser
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from akaribot.cli import i18n
from akaribot.cli.tui import _compat as compat
from akaribot.cli.tui import layout_tree
from akaribot.cli.tui.client import (
    CliClient,
    CliClientError,
    OperationResult,
    extract_json,
    open_local_instance,
    tail_text,
)

QUERY_TIMEOUT_SECONDS = 120.0
ACTION_TIMEOUT_SECONDS = 1800.0
SERVE_READY_SECONDS = 60.0
SERVE_STOP_SECONDS = 10.0
DEFAULT_PREVIEW_URL = "http://127.0.0.1:4173/"
DEFAULT_DEV_URL = "http://127.0.0.1:5173/"
DEV_READY_SECONDS = 600.0
OUTPUT_LIMIT = 600
LOG_LINE_LIMIT = 400
STREAM_TAIL_LINES = 40

CHOICE_DRY_RUN = "dry"
CHOICE_DEPLOY = "deploy"

_DOCS_WORKSPACE_ID = "page-docs"
_DOCS_DEFAULT_TREE: layout_tree.DockNode = layout_tree.DockSplit(
    "docs-root",
    "x",
    0.44,
    layout_tree.DockLeaf("list"),
    layout_tree.DockLeaf("detail"),
)


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)):
        return str(value)
    return str(value).strip()


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _parse_event(line: str) -> Mapping[str, Any]:
    if not line:
        return {}
    try:
        payload = json.loads(line)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, Mapping) else {}


def _event_detail(value: Any) -> str:
    payload = _mapping(value)
    key = _text(payload.get("key"))
    if not key:
        return "-"
    params = {("name" if name == "key" else name): item for name, item in _mapping(payload.get("params")).items()}
    return i18n.t(key, **params)


def _int_of(value: Any, default: int = 500) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class DocsPageRow:
    """文档包中的一个页面。

    :param path: 相对包文档目录的路径。
    :param title: 侧边栏标题。
    :param order: 排序权重。
    :param description: 一句话说明。
    """

    path: str
    title: str = ""
    order: int = 500
    description: str = ""

    @property
    def display_title(self) -> str:
        """返回页面标题，默认使用路径。"""
        return self.title or self.path


@dataclass(frozen=True)
class DocsPackageRow:
    """一个提供文档的包。

    :param key: URL 与目录使用的唯一简称。
    :param group: 分组。
    :param dist: 分发名。
    :param version: 已安装版本。
    :param title: 展示标题。
    :param summary: 一句话简介。
    :param pages: 页面清单。
    :param doc_path: 包内文档目录。
    :param editable: 是否为可编辑安装。
    :param order: 排序权重。
    :param category: 侧边栏分类，空字符串表示不分类。
    :param category_order: 分类排序权重。
    """

    key: str
    group: str = ""
    dist: str = ""
    version: str = ""
    title: str = ""
    summary: str = ""
    pages: tuple[DocsPageRow, ...] = ()
    doc_path: str = ""
    editable: bool = False
    order: int = 500
    category: str = ""
    category_order: int = 500

    @property
    def display_title(self) -> str:
        """返回展示标题，默认使用 key。"""
        return self.title or self.key

    def haystack(self) -> str:
        """返回搜索用的匹配文本，已完成大小写折叠。"""
        parts = [self.key, self.group, self.dist, self.title, self.summary, self.version]
        parts.extend(page.title for page in self.pages)
        return " ".join(part for part in parts if part).casefold()

    def matches(self, query: str) -> bool:
        """按空白分词执行子串匹配，全部词均匹配时才判定为匹配。

        :param query: 搜索词。
        :return: 是否命中。
        """
        tokens = query.casefold().split()
        if not tokens:
            return True
        haystack = self.haystack()
        return all(token in haystack for token in tokens)


@dataclass(frozen=True)
class ToolchainInfo:
    """Node.js 与 npm 的探测结果。

    :param node: node 可执行文件路径。
    :param npm: npm 可执行文件路径。
    :param node_version: node 版本。
    :param npm_version: npm 版本。
    :param ready: 是否满足构建要求。
    :param detail: 版本摘要或不可用的原因。
    """

    node: str = ""
    npm: str = ""
    node_version: str = ""
    npm_version: str = ""
    ready: bool = True
    detail: str = ""


@dataclass(frozen=True)
class DocsView:
    """一次文档快照。

    :param packages: 文档包清单。
    :param toolchain: 构建工具链状态。
    :param config: 文档配置摘要。
    :param build: 最近一次构建记录。
    :param deploys: 最近的部署记录。
    :param warnings: 目录构建期间的回退说明。
    """

    packages: tuple[DocsPackageRow, ...] = ()
    toolchain: ToolchainInfo = field(default_factory=ToolchainInfo)
    config: Mapping[str, Any] = field(default_factory=dict)
    build: Mapping[str, Any] | None = None
    deploys: tuple[Mapping[str, Any], ...] = ()
    warnings: tuple[str, ...] = ()


def _page_from(value: Any) -> DocsPageRow:
    if isinstance(value, str):
        return DocsPageRow(path=value)
    info = _mapping(value)
    path = _text(info.get("path"))
    return DocsPageRow(
        path=path,
        title=_text(info.get("title")),
        order=_int_of(info.get("order")),
        description=_text(info.get("description")),
    )


def _package_from(value: Any) -> DocsPackageRow:
    info = _mapping(value)
    pages = tuple(_page_from(item) for item in info.get("pages") or () if item)
    editable = info.get("editable")
    return DocsPackageRow(
        key=_text(info.get("key")),
        group=_text(info.get("group")),
        dist=_text(info.get("dist")),
        version=_text(info.get("version")),
        title=_text(info.get("title")),
        summary=_text(info.get("summary")),
        pages=pages,
        doc_path=_text(info.get("doc_path")),
        editable=bool(editable) if isinstance(editable, bool) else _text(editable).casefold() in {"1", "true", "yes"},
        order=_int_of(info.get("order")),
        category=_text(info.get("category")),
        category_order=_int_of(info.get("category_order")),
    )


def normalize_view(payload: Any) -> DocsView:
    """将 ``docs list --json`` 的输出规范化为视图。

    :param payload: ``json.loads`` 的结果。
    :return: 规范化后的视图。
    """
    info = _mapping(payload)
    toolchain = _mapping(info.get("toolchain"))
    packages = tuple(_package_from(item) for item in info.get("packages") or () if item)
    builds = info.get("build")
    deploys = tuple(_mapping(item) for item in info.get("deploys") or () if isinstance(item, Mapping))
    warnings = tuple(text for item in info.get("warnings") or () if (text := _text(item)))
    return DocsView(
        packages=packages,
        toolchain=ToolchainInfo(
            node=_text(toolchain.get("node")),
            npm=_text(toolchain.get("npm")),
            node_version=_text(toolchain.get("node_version")),
            npm_version=_text(toolchain.get("npm_version")),
            ready=bool(toolchain.get("ready")),
            detail=_text(toolchain.get("detail")),
        ),
        config=_mapping(info.get("config")),
        build=_mapping(builds) if isinstance(builds, Mapping) else None,
        deploys=deploys,
        warnings=warnings,
    )


class DocsSourceError(RuntimeError):
    """数据源不可用（子进程缺失、退出码非零或输出不是 JSON）。"""


@runtime_checkable
class DocsSource(Protocol):
    """文档数据源接口。测试注入模拟对象，实际运行通过子进程访问。"""

    def load(self) -> DocsView:
        """返回文档包、工具链与最近状态。"""

    async def build(self, keys: Sequence[str], on_line: Callable[[str], None] | None = None) -> OperationResult:
        """构建指定包。``keys`` 为空时构建全部，输出行逐条传递至 ``on_line`` 回调。"""

    async def sync_theme(self, on_line: Callable[[str], None] | None = None) -> OperationResult:
        """同步主题模板子模块，git 输出行逐条传递至 ``on_line`` 回调。"""

    async def install_dependencies(self, on_line: Callable[[str], None] | None = None) -> OperationResult:
        """安装主题依赖，npm 输出行逐条传递至 ``on_line`` 回调。"""

    async def start_server(self) -> str:
        """启动预览服务并返回站点 URL。"""

    async def stop_server(self) -> None:
        """停止预览服务。"""

    async def start_dev(self, on_event: Callable[[Mapping[str, Any]], None] | None = None) -> str:
        """启动开发模式预览并返回站点 URL。就绪后的事件逐条传递至 ``on_event`` 回调。"""

    async def stop_dev(self) -> None:
        """停止开发模式预览。"""

    def deploy(self, provider: str | None, dry_run: bool) -> OperationResult:
        """部署站点。``dry_run`` 为 ``True`` 时仅统计即将发生更改的文件。"""


class StaticDocsSource:
    """固定数据的进程内模拟数据源，供自动化检查与自检使用。

    :param view: ``load`` 直接返回的视图。
    :param build_result: 构建返回值。默认按包数量返回成功。
    :param stream_lines: 构建期间逐行回放的内容。
    :param sync_result: 主题同步返回值。
    :param install_result: 依赖安装返回值。
    :param deploy_result: 部署返回值。默认按部署方式返回成功。
    :param url: 预览服务返回的地址。
    :param serve_error: 非空时 ``start_server`` 抛出该错误。
    """

    def __init__(
        self,
        view: DocsView | None = None,
        *,
        build_result: OperationResult | None = None,
        stream_lines: Sequence[str] = (),
        sync_result: OperationResult | None = None,
        install_result: OperationResult | None = None,
        deploy_result: OperationResult | None = None,
        url: str = DEFAULT_PREVIEW_URL,
        serve_error: str = "",
        dev_url: str = DEFAULT_DEV_URL,
        dev_error: str = "",
        dev_events: Sequence[Mapping[str, Any]] = (),
    ) -> None:
        self._view = view or DocsView()
        self._build_result = build_result
        self.stream_lines = tuple(stream_lines)
        self._sync_result = sync_result
        self._install_result = install_result
        self._deploy_result = deploy_result
        self.url = url
        self.serve_error = serve_error
        self.dev_url = dev_url
        self.dev_error = dev_error
        self.dev_events = tuple(dev_events)
        self.calls = {
            "load": 0,
            "build": 0,
            "serve": 0,
            "stop": 0,
            "deploy": 0,
            "sync_theme": 0,
            "install_deps": 0,
            "dev": 0,
            "stop_dev": 0,
        }
        self.build_keys: list[tuple[str, ...]] = []
        self.deploys: list[tuple[str | None, bool]] = []
        self.serving = False
        self.dev_serving = False

    @property
    def server_running(self) -> bool:
        """返回预览服务是否处于运行状态。"""
        return self.serving

    def set_view(self, view: DocsView) -> None:
        """替换模拟对象返回的视图。"""
        self._view = view

    def load(self) -> DocsView:
        """参见 :meth:`DocsSource.load`。"""
        self.calls["load"] += 1
        return self._view

    async def build(self, keys: Sequence[str], on_line: Callable[[str], None] | None = None) -> OperationResult:
        """参见 :meth:`DocsSource.build`。"""
        self.calls["build"] += 1
        self.build_keys.append(tuple(keys))
        if on_line is not None:
            for line in self.stream_lines:
                on_line(line)
        if self._build_result is not None:
            return self._build_result
        count = len(keys) or len(self._view.packages)
        return OperationResult(True, i18n.t("cli.tui.docs.build_done", count=count, duration=0), "stub")

    async def sync_theme(self, on_line: Callable[[str], None] | None = None) -> OperationResult:
        """参见 :meth:`DocsSource.sync_theme`。"""
        self.calls["sync_theme"] += 1
        if self._sync_result is not None:
            return self._sync_result
        return OperationResult(True, i18n.t("cli.tui.docs.theme_current", after="-"), "stub")

    async def install_dependencies(self, on_line: Callable[[str], None] | None = None) -> OperationResult:
        """参见 :meth:`DocsSource.install_dependencies`。"""
        self.calls["install_deps"] += 1
        if self._install_result is not None:
            return self._install_result
        return OperationResult(True, i18n.t("cli.tui.docs.deps_ready", version="-"), "stub")

    async def start_server(self) -> str:
        """参见 :meth:`DocsSource.start_server`。"""
        self.calls["serve"] += 1
        if self.serve_error:
            raise DocsSourceError(self.serve_error)
        self.serving = True
        return self.url

    async def stop_server(self) -> None:
        """参见 :meth:`DocsSource.stop_server`。"""
        self.calls["stop"] += 1
        self.serving = False

    @property
    def dev_running(self) -> bool:
        """返回开发模式预览是否处于运行状态。"""
        return self.dev_serving

    async def start_dev(self, on_event: Callable[[Mapping[str, Any]], None] | None = None) -> str:
        """参见 :meth:`DocsSource.start_dev`。"""
        self.calls["dev"] += 1
        if self.dev_error:
            raise DocsSourceError(self.dev_error)
        if on_event is not None:
            for event in self.dev_events:
                on_event(event)
        self.dev_serving = True
        return self.dev_url

    async def stop_dev(self) -> None:
        """参见 :meth:`DocsSource.stop_dev`。"""
        self.calls["stop_dev"] += 1
        self.dev_serving = False

    def deploy(self, provider: str | None, dry_run: bool) -> OperationResult:
        """参见 :meth:`DocsSource.deploy`。"""
        self.calls["deploy"] += 1
        self.deploys.append((provider, dry_run))
        if self._deploy_result is not None:
            return self._deploy_result
        if dry_run:
            message = i18n.t("cli.docs.deploy.dry_run", uploaded=0, deleted=0, skipped=0)
            return OperationResult(True, message, "stub")
        return OperationResult(True, i18n.t("cli.tui.docs.deploy_done", detail=self.url), "stub")


_ACTIVE_DOCS_SOURCES: weakref.WeakSet[SubprocessDocsSource] = weakref.WeakSet()
_ATEXIT_REGISTERED = False


def _terminate_active_docs_sources() -> None:
    for source in list(_ACTIVE_DOCS_SOURCES):
        source._terminate_at_exit()


class SubprocessDocsSource:
    """通过 ``akaribot docs ...`` 子进程读取状态并执行操作。

    :param root: 实例根目录。默认按 ``AKARI_INSTANCE_DIR`` 与向上查找定位。
    :param query_timeout: 查询类调用的秒数上限。
    :param action_timeout: 构建与部署的秒数上限。
    :param serve_timeout: 等待预览服务就绪的秒数上限。
    :param dev_timeout: 等待开发模式就绪的秒数上限。首次运行可能先安装依赖。
    :param runner: 子进程执行函数，签名与 :func:`subprocess.run` 相同，测试可注入。
    """

    def __init__(
        self,
        *,
        root: Path | str | None = None,
        query_timeout: float = QUERY_TIMEOUT_SECONDS,
        action_timeout: float = ACTION_TIMEOUT_SECONDS,
        serve_timeout: float = SERVE_READY_SECONDS,
        dev_timeout: float = DEV_READY_SECONDS,
        runner: Any | None = None,
    ) -> None:
        self.query_timeout = query_timeout
        self.action_timeout = action_timeout
        self.serve_timeout = serve_timeout
        self.dev_timeout = dev_timeout
        self.calls = {
            "load": 0,
            "build": 0,
            "serve": 0,
            "stop": 0,
            "deploy": 0,
            "sync_theme": 0,
            "install_deps": 0,
            "dev": 0,
            "stop_dev": 0,
        }
        self._client = CliClient(root=root, timeout=query_timeout, runner=runner)
        self._process: asyncio.subprocess.Process | None = None
        self._dev_process: asyncio.subprocess.Process | None = None
        self._dev_task: asyncio.Task[None] | None = None

    @property
    def root(self) -> Path:
        """返回实例根目录，依次采用指定路径、当前实例或自动定位结果。"""
        return self._client.root

    @property
    def server_running(self) -> bool:
        """返回预览服务子进程是否仍在运行。"""
        process = self._process
        return process is not None and process.returncode is None

    @property
    def dev_running(self) -> bool:
        """返回开发模式子进程是否仍在运行。"""
        process = self._dev_process
        return process is not None and process.returncode is None

    def load(self) -> DocsView:
        """参见 :meth:`DocsSource.load`。"""
        self.calls["load"] += 1
        if self._client.is_local:
            return normalize_view(self._local_load_payload())
        payload = self._invoke(("docs", "list", "--json"), timeout=self.query_timeout)
        return normalize_view(payload)

    def _local_load_payload(self) -> dict[str, Any]:
        from akaribot.cli.docs_engine.catalog import load_catalog
        from akaribot.cli.docs_engine.config import CONFIG_FILENAME, load_config
        from akaribot.cli.docs_engine.model import DocsError
        from akaribot.cli.docs_engine.state import load_state
        from akaribot.cli.docs_engine.theme import resolve_theme
        from akaribot.cli.docs_engine.toolchain import detect

        try:
            target = open_local_instance(self.root)
            config = load_config(target)
            theme = resolve_theme(config)
            catalog = load_catalog(
                target,
                labels=config.labels,
                locales=[locale.tag for locale in config.locales],
                summary=True,
            )
            toolchain = detect(theme.node_major)
        except DocsError as error:
            params = dict(error.params)
            if "key" in params:
                params["name"] = params.pop("key")
            raise DocsSourceError(i18n.t(error.key, **params)) from error
        except Exception as error:  # noqa: BLE001 - 本地文档目录读取失败统一转换为数据源异常。
            raise DocsSourceError(str(error)) from error
        state = load_state(target)
        build_state = state.get("build")
        deploys = state.get("deploys")
        config_path = Path(config.root) / CONFIG_FILENAME
        warnings = list(catalog.warnings)
        return {
            "instance": str(target.root),
            "config": {
                "path": str(config_path) if config_path.is_file() else None,
                "site": {
                    "title": config.site.title,
                    "lang": config.site.lang,
                    "base": config.base,
                    "logo": config.site.logo,
                    "avatar": config.site.avatar,
                    "favicon": config.site.favicon,
                    "command_prefix": config.site.command_prefix,
                },
                "locales": [
                    {"tag": locale.tag, "label": locale.label, "title": locale.title} for locale in config.locales
                ],
                "labels": dict(config.labels),
                "group_titles": dict(config.group_titles),
                "icons": dict(config.icons),
                "category_icons": dict(config.category_icons),
                "assets": dict(config.assets),
                "out_dir": str(config.out_dir),
                "theme": {"source": config.theme.source, "color": config.theme.color},
            },
            "toolchain": {
                "node": toolchain.node,
                "npm": toolchain.npm,
                "node_version": toolchain.node_version,
                "npm_version": toolchain.npm_version,
                "ready": toolchain.ready,
                "detail": toolchain.detail,
            },
            "packages": [
                {
                    "key": package.key,
                    "group": package.group,
                    "dist": package.dist,
                    "name": package.name,
                    "version": package.version,
                    "title": package.title,
                    "summary": package.summary,
                    "order": package.order,
                    "category": package.category,
                    "category_order": package.category_order,
                    "doc_path": str(package.doc_path),
                    "logo": package.logo,
                    "avatar": package.avatar,
                    "editable": package.editable,
                    "pages": [
                        {
                            "path": page.path,
                            "title": page.title,
                            "order": page.order,
                            "description": page.description,
                        }
                        for page in package.pages
                    ],
                }
                for package in catalog.packages
            ],
            "warnings": warnings,
            "build": dict(build_state) if isinstance(build_state, Mapping) and build_state else None,
            "deploys": deploys if isinstance(deploys, list) else [],
            "instance_warnings": warnings,
        }

    async def build(self, keys: Sequence[str], on_line: Callable[[str], None] | None = None) -> OperationResult:
        """参见 :meth:`DocsSource.build`。``--json`` 输出构建摘要，stderr 逐行返回日志。"""
        self.calls["build"] += 1
        argv = ["docs", "build", "--json"]
        for key in keys:
            argv += ["--package", str(key)]
        return await self._stream_action(argv, self.action_timeout, on_line)

    def deploy(self, provider: str | None, dry_run: bool) -> OperationResult:
        """参见 :meth:`DocsSource.deploy`。界面已确认，子进程指定 ``--yes``。"""
        self.calls["deploy"] += 1
        argv = ["docs", "deploy", "--json", "--yes"]
        if provider:
            argv += ["--provider", provider]
        if dry_run:
            argv.append("--dry-run")
        return self._action(argv, self.action_timeout)

    async def start_server(self) -> str:
        """启动 ``docs serve --json --no-build`` 并等待首行就绪事件。"""
        self.calls["serve"] += 1
        try:
            process = await self._client.spawn_async(("docs", "serve", "--json", "--no-build", "--port", "0"))
        except CliClientError as error:
            raise self._translate_error(error, "docs serve --json --no-build --port 0") from error
        self._process = process
        self._register_exit_hook()
        stream = process.stdout
        try:
            raw = await asyncio.wait_for(
                stream.readline() if stream is not None else _empty(), timeout=self.serve_timeout
            )
        except TimeoutError:
            await self._terminate(process)
            self._process = None
            raise DocsSourceError(i18n.t("cli.tui.docs.src_serve_timeout", seconds=f"{self.serve_timeout:g}")) from None
        line = raw.decode("utf-8", errors="replace").strip()
        url = ""
        if line:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                event = None
            if isinstance(event, Mapping) and event.get("event") == "ready":
                url = _text(event.get("url"))
        if not url:
            detail = await self._drain_stderr(process)
            code = await process.wait()
            self._process = None
            raise DocsSourceError(
                i18n.t(
                    "cli.tui.docs.src_serve_exit",
                    code=code,
                    detail=detail or line or i18n.t("cli.tui.common.no_output"),
                )
            )
        return url

    async def stop_server(self) -> None:
        """参见 :meth:`DocsSource.stop_server`。先终止，超时后强制结束。"""
        self.calls["stop"] += 1
        process = self._process
        self._process = None
        if process is None or process.returncode is not None:
            return
        await self._terminate(process)

    async def start_dev(self, on_event: Callable[[Mapping[str, Any]], None] | None = None) -> str:
        """启动 ``docs dev --json`` 并读取就绪事件。其余事件传递至 ``on_event`` 回调。"""
        self.calls["dev"] += 1
        try:
            process = await self._client.spawn_async(("docs", "dev", "--json", "--port", "0"))
        except CliClientError as error:
            raise self._translate_error(error, "docs dev --json --port 0") from error
        self._dev_process = process
        self._register_exit_hook()
        stream = process.stdout
        deadline = time.monotonic() + self.dev_timeout
        while True:
            remaining = deadline - time.monotonic()
            try:
                raw = await asyncio.wait_for(
                    stream.readline() if stream is not None else _empty(), timeout=max(0.1, remaining)
                )
            except TimeoutError:
                await self._terminate(process)
                self._dev_process = None
                raise DocsSourceError(
                    i18n.t("cli.tui.docs.src_serve_timeout", seconds=f"{self.dev_timeout:g}")
                ) from None
            line = raw.decode("utf-8", errors="replace").strip()
            event = _parse_event(line)
            if event.get("event") == "ready":
                url = _text(event.get("url"))
                if url:
                    self._dev_task = asyncio.create_task(self._pump_dev(process, on_event))
                    return url
            if on_event is not None and line:
                on_event(event or {"event": "log", "line": line})
            if not line and process.returncode is not None:
                detail = await self._drain_stderr(process)
                code = await process.wait()
                self._dev_process = None
                raise DocsSourceError(i18n.t("cli.tui.docs.src_dev_exit", code=code, detail=detail))

    async def stop_dev(self) -> None:
        """参见 :meth:`DocsSource.stop_dev`。先终止，超时后强制结束。"""
        self.calls["stop_dev"] += 1
        task, self._dev_task = self._dev_task, None
        if task is not None and not task.done():
            task.cancel()
        process = self._dev_process
        self._dev_process = None
        if process is None or process.returncode is not None:
            return
        await self._terminate(process)

    async def _pump_dev(
        self,
        process: asyncio.subprocess.Process,
        on_event: Callable[[Mapping[str, Any]], None] | None,
    ) -> None:
        async def forward(stream: asyncio.StreamReader | None, from_stdout: bool) -> None:
            if stream is None:
                return
            while True:
                raw = await stream.readline()
                if not raw:
                    return
                line = raw.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                if on_event is not None:
                    event = _parse_event(line) if from_stdout else {}
                    on_event(event or {"event": "log", "line": line})

        try:
            await asyncio.gather(forward(process.stdout, True), forward(process.stderr, False))
        except asyncio.CancelledError:
            raise
        finally:
            code = await process.wait()
            if self._dev_process is process:
                self._dev_process = None
            if on_event is not None:
                on_event({"event": "exit", "code": code})

    def _register_exit_hook(self) -> None:
        # 界面异常退出时事件循环可能先关闭，进程必须在解释器退出前终止。
        global _ATEXIT_REGISTERED
        _ACTIVE_DOCS_SOURCES.add(self)
        if not _ATEXIT_REGISTERED:
            _ATEXIT_REGISTERED = True
            atexit.register(_terminate_active_docs_sources)

    def _terminate_at_exit(self) -> None:
        for process in (self._process, self._dev_process):
            if process is not None and process.returncode is None:
                process.terminate()

    async def _terminate(self, process: asyncio.subprocess.Process) -> None:
        if process.returncode is not None:
            return
        process.terminate()
        try:
            await asyncio.wait_for(process.wait(), timeout=SERVE_STOP_SECONDS)
        except TimeoutError:
            process.kill()
            await process.wait()

    @staticmethod
    async def _drain_stderr(process: asyncio.subprocess.Process) -> str:
        stream = process.stderr
        if stream is None:
            return ""
        try:
            raw = await asyncio.wait_for(stream.read(), timeout=5.0)
        except TimeoutError:
            return ""
        return tail_text(raw.decode("utf-8", errors="replace"), OUTPUT_LIMIT)

    def _translate_error(self, error: CliClientError, label: str) -> DocsSourceError:
        if error.kind == "missing":
            return DocsSourceError(i18n.t("cli.tui.docs.src_exe_missing", path=error.argv[0], error=error.cause))
        if error.kind == "timeout":
            limit = error.timeout if error.timeout is not None else self.query_timeout
            return DocsSourceError(i18n.t("cli.tui.docs.src_timeout", cmd=label, seconds=f"{limit:g}"))
        if error.kind == "exit":
            return DocsSourceError(
                i18n.t(
                    "cli.tui.docs.src_exit_code",
                    cmd=label,
                    code=error.returncode,
                    tail=tail_text(error.stderr, OUTPUT_LIMIT),
                )
            )
        if error.kind == "empty":
            return DocsSourceError(i18n.t("cli.tui.docs.src_empty_output", label=label))
        if error.kind in ("bad_json", "bad_payload"):
            return DocsSourceError(i18n.t("cli.tui.docs.src_bad_json", label=label, error=error.cause or error))
        return DocsSourceError(i18n.t("cli.tui.docs.src_oserror", cmd=label, error=error.cause or error))

    def _invoke(self, args: Sequence[str], *, timeout: float) -> Mapping[str, Any]:
        label = " ".join(args)
        try:
            payload = self._client.run_json(args, timeout=timeout, expect_mapping=True)
        except CliClientError as error:
            raise self._translate_error(error, label) from error
        return payload

    async def _stream_command(
        self,
        args: Sequence[str],
        timeout: float,
        on_line: Callable[[str], None] | None,
    ) -> tuple[int, str, str]:
        label = " ".join(args)
        try:
            process = await self._client.spawn_async(args)
        except CliClientError as error:
            raise self._translate_error(error, label) from error
        stdout_chunks: list[bytes] = []
        stderr_tail: deque[str] = deque(maxlen=STREAM_TAIL_LINES)
        try:
            returncode = await asyncio.wait_for(
                self._pump_process(process, stdout_chunks, stderr_tail, on_line),
                timeout=timeout,
            )
        except TimeoutError:
            process.kill()
            await process.wait()
            raise DocsSourceError(i18n.t("cli.tui.docs.src_timeout", cmd=label, seconds=f"{timeout:g}")) from None
        stdout = b"".join(stdout_chunks).decode("utf-8", errors="replace")
        detail = tail_text("\n".join(stderr_tail), OUTPUT_LIMIT)
        return returncode, stdout, detail

    async def _stream_action(
        self,
        args: Sequence[str],
        timeout: float,
        on_line: Callable[[str], None] | None,
    ) -> OperationResult:
        try:
            returncode, stdout, detail = await self._stream_command(args, timeout, on_line)
        except DocsSourceError as error:
            return OperationResult(False, i18n.t("cli.tui.docs.build_failed", detail=str(error)), str(error))
        if returncode != 0:
            detail = detail or tail_text(stdout, OUTPUT_LIMIT) or i18n.t("cli.tui.common.no_output")
            return OperationResult(False, i18n.t("cli.tui.docs.build_failed", detail=detail), detail)
        try:
            payload = self._parse(stdout, " ".join(args))
        except DocsSourceError as error:
            return OperationResult(False, i18n.t("cli.tui.docs.build_failed", detail=str(error)), str(error))
        packages = payload.get("packages")
        count = len(packages) if isinstance(packages, (list, tuple)) else 0
        try:
            duration = int(payload.get("duration_ms") or 0)
        except (TypeError, ValueError):
            duration = 0
        key = "cli.tui.docs.build_reused" if bool(payload.get("reused")) else "cli.tui.docs.build_done"
        return OperationResult(
            True,
            i18n.t(key, count=count, duration=duration),
            detail or tail_text(_text(payload.get("log")), OUTPUT_LIMIT),
        )

    async def sync_theme(self, on_line: Callable[[str], None] | None = None) -> OperationResult:
        """参见 :meth:`DocsSource.sync_theme`。git 输出逐行返回。"""
        self.calls["sync_theme"] += 1
        args = ("docs", "sync-theme", "--json")
        try:
            returncode, stdout, detail = await self._stream_command(args, self.action_timeout, on_line)
        except DocsSourceError as error:
            return OperationResult(False, i18n.t("cli.tui.docs.theme_sync_failed", detail=str(error)), str(error))
        if returncode != 0:
            detail = detail or tail_text(stdout, OUTPUT_LIMIT) or i18n.t("cli.tui.common.no_output")
            return OperationResult(False, i18n.t("cli.tui.docs.theme_sync_failed", detail=detail), detail)
        try:
            payload = self._parse(stdout, " ".join(args))
        except DocsSourceError as error:
            return OperationResult(False, i18n.t("cli.tui.docs.theme_sync_failed", detail=str(error)), str(error))
        before = _text(payload.get("before"))[:12] or i18n.t("cli.docs.sync_theme.uninitialized")
        after = _text(payload.get("after"))[:12] or "-"
        if bool(payload.get("changed")):
            message = i18n.t("cli.tui.docs.theme_synced", before=before, after=after)
        else:
            message = i18n.t("cli.tui.docs.theme_current", after=after)
        return OperationResult(True, message, detail or tail_text(_text(payload.get("log")), OUTPUT_LIMIT))

    async def install_dependencies(self, on_line: Callable[[str], None] | None = None) -> OperationResult:
        """参见 :meth:`DocsSource.install_dependencies`。npm 输出逐行返回。"""
        self.calls["install_deps"] += 1
        args = ("docs", "install-deps", "--json")
        try:
            returncode, stdout, detail = await self._stream_command(args, self.action_timeout, on_line)
        except DocsSourceError as error:
            return OperationResult(False, i18n.t("cli.tui.docs.deps_failed", detail=str(error)), str(error))
        if returncode != 0:
            detail = detail or tail_text(stdout, OUTPUT_LIMIT) or i18n.t("cli.tui.common.no_output")
            return OperationResult(False, i18n.t("cli.tui.docs.deps_failed", detail=detail), detail)
        try:
            payload = self._parse(stdout, " ".join(args))
        except DocsSourceError as error:
            return OperationResult(False, i18n.t("cli.tui.docs.deps_failed", detail=str(error)), str(error))
        version = _text(payload.get("vitepress")) or "-"
        return OperationResult(
            True,
            i18n.t("cli.tui.docs.deps_ready", version=version),
            detail or tail_text(_text(payload.get("path")), OUTPUT_LIMIT),
        )

    @staticmethod
    async def _pump_process(
        process: asyncio.subprocess.Process,
        stdout_chunks: list[bytes],
        stderr_tail: deque[str],
        on_line: Callable[[str], None] | None,
    ) -> int:
        async def collect_stdout() -> None:
            stream = process.stdout
            if stream is not None:
                stdout_chunks.append(await stream.read())

        async def pump_stderr() -> None:
            stream = process.stderr
            if stream is None:
                return
            async for raw in stream:
                line = raw.decode("utf-8", errors="replace").rstrip()
                if not line:
                    continue
                stderr_tail.append(line)
                if on_line is not None:
                    on_line(line)

        await asyncio.gather(collect_stdout(), pump_stderr())
        return await process.wait()

    def _action(self, args: Sequence[str], timeout: float) -> OperationResult:
        fail_key = "cli.tui.docs.deploy_failed"
        label = " ".join(args)
        try:
            completed = self._client.run(args, timeout=timeout)
        except CliClientError as error:
            if error.kind == "timeout":
                return OperationResult(
                    False,
                    i18n.t(fail_key, detail=i18n.t("cli.tui.docs.src_timeout", cmd=label, seconds=f"{timeout:g}")),
                )
            cause = error.cause
            detail = f"{type(cause).__name__}: {cause}" if cause is not None else str(error)
            return OperationResult(False, i18n.t(fail_key, detail=detail))
        if completed.returncode != 0:
            detail = (
                tail_text(completed.stderr, OUTPUT_LIMIT)
                or tail_text(completed.stdout, OUTPUT_LIMIT)
                or i18n.t("cli.tui.common.no_output")
            )
            return OperationResult(False, i18n.t(fail_key, detail=detail), detail)
        try:
            payload = self._parse(completed.stdout, label)
        except DocsSourceError as error:
            return OperationResult(False, i18n.t(fail_key, detail=str(error)), str(error))
        if bool(payload.get("dry_run")):
            message = i18n.t(
                "cli.docs.deploy.dry_run",
                uploaded=payload.get("uploaded", 0),
                deleted=payload.get("deleted", 0),
                skipped=payload.get("skipped", 0),
            )
            return OperationResult(True, message, tail_text(_text(payload.get("detail")), OUTPUT_LIMIT))
        detail = _text(payload.get("url")) or _text(payload.get("detail")) or payload.get("provider", "")
        return OperationResult(
            True,
            i18n.t("cli.tui.docs.deploy_done", detail=detail),
            tail_text(_text(payload.get("detail")), OUTPUT_LIMIT),
        )

    def _parse(self, stdout: str, label: str) -> Mapping[str, Any]:
        try:
            payload = extract_json(stdout)
        except json.JSONDecodeError as error:
            raise DocsSourceError(i18n.t("cli.tui.docs.src_bad_json", label=label, error=error)) from error
        except ValueError:
            raise DocsSourceError(i18n.t("cli.tui.docs.src_empty_output", label=label)) from None
        if not isinstance(payload, Mapping):
            raise DocsSourceError(
                i18n.t("cli.tui.docs.src_bad_json", label=label, error=i18n.t("cli.common.json_not_object"))
            )
        return payload


async def _empty() -> bytes:
    return b""


@dataclass(frozen=True)
class DocsLayout:
    """文档列表的列宽配置。

    :param key_width: key 列宽。
    :param version_width: 版本列宽。
    :param title_width: 标题列宽。
    :param group_width: 分组列宽。``0`` 表示本屏没有这一列。
    """

    key_width: int
    version_width: int
    title_width: int
    group_width: int


class DocsPage(compat.Vertical):
    """文档页控件。

    :param source: 数据源，默认为 :class:`SubprocessDocsSource`。
    :param cache_ttl: 缓存有效期秒数。构建成功后立即标记站点可用。
    """

    # 页脚仅保留高频键，部署与打开浏览器等低频操作通过按钮与详情提示展示。
    BINDINGS = compat.bindings(
        ("r", "refresh", i18n.t("cli.tui.docs.action_refresh")),
        ("slash", "focus_search", i18n.t("cli.tui.docs.bind_search")),
        ("space", "toggle_select", i18n.t("cli.tui.docs.bind_toggle")),
        ("b", "build", i18n.t("cli.tui.docs.action_build")),
        ("p", "serve", i18n.t("cli.tui.docs.action_serve")),
        ("e", "dev", i18n.t("cli.tui.docs.action_dev")),
        ("o", "open", i18n.t("cli.tui.docs.action_open"), False),
        ("m", "more", i18n.t("cli.tui.docs.button_more"), False),
        ("a", "select_all", i18n.t("cli.tui.docs.bind_select_all"), False),
        ("c", "clear_selection", i18n.t("cli.tui.docs.bind_clear"), False),
        ("l", "toggle_log", i18n.t("cli.tui.common.bind_toggle_log"), False),
        ("escape", "clear_search", i18n.t("cli.tui.docs.bind_clear_search"), False),
    )

    can_focus = True

    DEFAULT_CSS = """
    DocsPage {
        layout: vertical;
        height: 1fr;
    }
    DocsPage #search-row {
        height: 3;
        align-vertical: middle;
    }
    DocsPage #search {
        width: 1fr;
        min-width: 16;
    }
    DocsPage #count {
        height: 1;
        padding: 0 1;
        color: $text-muted;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    DocsPage #body {
        height: 1fr;
    }
    DocsPage #list-pane {
        width: 1fr;
        height: 1fr;
        min-width: 0;
    }
    DocsPage #columns {
        height: 1;
        padding: 0 1;
        color: $text-muted;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    DocsPage #docs-list {
        height: 1fr;
        border: round $primary;
    }
    DocsPage #docs-list > ListItem {
        padding: 0 1;
    }
    DocsPage #docs-list Static {
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    DocsPage #detail-pane {
        width: 1fr;
        height: 1fr;
        border: round $primary;
        padding: 0 1;
    }
    DocsPage #detail {
        width: 1fr;
    }
    DocsPage #log-pane {
        height: 7;
        min-height: 4;
        border: round $primary;
        padding: 0 1;
        display: none;
    }
    DocsPage #log {
        width: 1fr;
    }
    DocsPage #actions {
        height: auto;
        padding: 0 0 0 1;
    }
    DocsPage #actions Button {
        min-width: 0;
    }
    DocsPage #status-row {
        height: 1;
    }
    DocsPage #status {
        width: 1fr;
        height: 1;
        padding: 0 1;
        color: $text-muted;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    DocsPage #log-toggle {
        width: auto;
        height: 1;
        padding: 0 1;
        background: $panel;
        color: $primary;
        text-wrap: nowrap;
    }
    DocsPage #log-toggle:hover {
        background: $primary 25%;
        color: $text;
    }
    DocsPage #log-toggle:focus {
        background: $primary;
        color: $background;
        text-style: bold;
    }
    """

    def __init__(
        self,
        source: DocsSource | None = None,
        *,
        cache_ttl: float = 30.0,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self._activated = False
        self.source: DocsSource = source if source is not None else SubprocessDocsSource()
        self.cache_ttl = cache_ttl
        self.last_error: str = ""
        self.last_result: str = ""
        self._view: DocsView | None = None
        self._loaded_at: float = 0.0
        self._query: str = ""
        self._selected_key: str | None = None
        self._selected: set[str] = set()
        self._busy = False
        self._serving = False
        self._url = ""
        self._dev = False
        self._dev_url = ""
        self._dev_synced = 0
        self._built = False
        self._confirm = compat.PendingConfirm()
        self._rendered_rows: tuple[str, ...] = ()
        self._columns_rendered: str = ""
        self._detail_rendered: str = ""
        self._status_rendered: str = i18n.t("cli.tui.docs.status_ready")
        self._log_lines: list[str] = []
        self._log_visible = False

    def compose(self) -> compat.ComposeResult:
        """初始化页面控件树。"""
        with compat.Horizontal(id="search-row"):
            yield compat.Input(placeholder=i18n.t("cli.tui.docs.search_placeholder"), id="search")
        yield compat.Static(i18n.t("cli.tui.docs.status_loading"), id="count", markup=False)
        initial_tree = compat.load_page_layout(self, _DOCS_WORKSPACE_ID, _DOCS_DEFAULT_TREE)
        with compat.DockWorkspace(
            _DOCS_WORKSPACE_ID,
            _DOCS_DEFAULT_TREE,
            initial_tree=initial_tree,
            compact_min_width=70,
            compact_min_height=12,
            compact_hide_splitters=True,
            on_layout_changed=self._on_layout_changed,
            id="body",
        ):
            with compat.DockPane(
                "list",
                i18n.t("cli.tui.dock.pane_docs_list"),
                min_width=28,
                min_height=5,
                id="pane-docs-list",
            ):
                with compat.Vertical(id="list-pane"):
                    yield compat.Static("", id="columns", markup=False)
                    yield compat.ListView(id="docs-list")
            with compat.DockPane(
                "detail",
                i18n.t("cli.tui.dock.pane_docs_detail"),
                min_width=24,
                min_height=5,
                id="pane-docs-detail",
            ):
                with compat.VerticalScroll(id="detail-pane"):
                    yield compat.Static(i18n.t("cli.tui.docs.detail_placeholder"), id="detail", markup=False)
        with compat.VerticalScroll(id="log-pane"):
            yield compat.Static("", id="log", markup=False)
        yield compat.ButtonFlow(
            ("build", compat.key_hint(i18n.t("cli.tui.docs.action_build"), "b"), "primary"),
            ("serve", compat.key_hint(i18n.t("cli.tui.docs.action_serve"), "p")),
            ("dev", compat.key_hint(i18n.t("cli.tui.docs.action_dev"), "e")),
            ("open", compat.key_hint(i18n.t("cli.tui.docs.action_open"), "o")),
            ("more", compat.key_hint(i18n.t("cli.tui.docs.button_more"), "m")),
            ("refresh", compat.key_hint(i18n.t("cli.tui.docs.action_refresh"), "r")),
            id="actions",
        )
        with compat.Horizontal(id="status-row"):
            yield compat.Static(i18n.t("cli.tui.docs.status_ready"), id="status", markup=False)
            yield compat.LogToggle("", id="log-toggle", markup=False)

    def _on_layout_changed(self, tree: layout_tree.DockNode) -> None:
        compat.save_page_layout(self, _DOCS_WORKSPACE_ID, tree, _DOCS_DEFAULT_TREE)
        if self._view is not None and compat.mounted(self):
            self.call_after_refresh(self._render_list)

    def on_mount(self) -> None:
        """挂载后仅初始化控件。读取数据推迟至首次显示。"""
        compat.set_text_selection(self, False)
        self.query_one("#log-pane", compat.VerticalScroll).border_title = i18n.t("cli.tui.docs.log_title")
        self._sync_log_toggle()

    def activate(self) -> None:
        """首次显示时读取文档目录。"""
        if self._activated:
            return
        self._activated = True
        self.refresh_view(force=True)

    def focus_primary(self) -> None:
        """聚焦包列表。列表为空时聚焦页面容器，以保留全局键位。"""
        compat.focus_first(self, "#docs-list")

    # region 状态读取（供测试与 App 使用）

    @property
    def view(self) -> DocsView | None:
        """仅返回最近一次缓存的视图。"""
        return self._view

    @property
    def packages(self) -> tuple[DocsPackageRow, ...]:
        """返回缓存中的全部文档包。"""
        return self._view.packages if self._view else ()

    @property
    def visible_packages(self) -> tuple[DocsPackageRow, ...]:
        """返回应用当前搜索词后的文档包。"""
        packages = self.packages
        if not self._query.strip():
            return packages
        return tuple(package for package in packages if package.matches(self._query))

    @property
    def selected_package(self) -> DocsPackageRow | None:
        """返回列表当前高亮项对应的文档包。"""
        packages = self.visible_packages
        if not packages:
            return None
        try:
            list_view = self.query_one("#docs-list", compat.ListView)
        except Exception:  # noqa: BLE001 - 未挂载时按无选中处理。
            return None
        index = compat.highlighted_index(list_view)
        if index is None or index >= len(packages):
            return None
        return packages[index]

    @property
    def selected_keys(self) -> tuple[str, ...]:
        """返回当前选中的包 key，按视图顺序排列。"""
        return tuple(package.key for package in self.packages if package.key in self._selected)

    @property
    def search_query(self) -> str:
        """返回当前搜索词。"""
        return self._query

    @property
    def detail_text(self) -> str:
        """返回详情面板当前渲染结果中的纯文本。"""
        return self._detail_rendered

    @property
    def status_text(self) -> str:
        """返回状态栏当前文本。"""
        return self._status_rendered

    @property
    def log_text(self) -> str:
        """返回日志面板当前文本。"""
        return "\n".join(self._log_lines)

    @property
    def log_visible(self) -> bool:
        """返回日志面板是否可见。"""
        return self._log_visible

    @property
    def preview_url(self) -> str:
        """返回运行中的预览地址（开发模式优先）。未运行时为空字符串。"""
        if self._dev:
            return self._dev_url
        return self._url if self._serving else ""

    @property
    def server_running(self) -> bool:
        """返回静态预览服务是否处于运行状态。"""
        return self._serving

    @property
    def dev_running(self) -> bool:
        """返回开发模式预览是否处于运行状态。"""
        return self._dev

    @property
    def dev_synced(self) -> int:
        """返回最近一次同步涉及的文件数。"""
        return self._dev_synced

    def row_texts(self) -> tuple[str, ...]:
        """返回最近一次渲染结果中的列表行文本，供自动化检查核对宽度。"""
        return self._rendered_rows

    def column_text(self) -> str:
        """返回最近一次渲染结果中的表头文本。"""
        return self._columns_rendered

    # endregion

    # region 数据读取。

    def refresh_view(self, *, force: bool = False) -> None:
        """读取文档目录。

        :param force: 为 ``True`` 时忽略缓存。
        """
        # 刷新可能改变目标集合，必须清除待确认状态。
        self._confirm.reset()
        if not force and self._view is not None and self._cache_age() < self.cache_ttl:
            self._render_list()
            self._set_status(i18n.t("cli.tui.docs.status_cached", age=f"{self._cache_age():.1f}"))
            return
        self._set_status(i18n.t("cli.tui.docs.status_loading"))
        self.run_worker(self._load(), group="docs-load", exclusive=True)

    def _cache_age(self) -> float:
        if not self._loaded_at:
            return float("inf")
        return max(0.0, time.monotonic() - self._loaded_at)

    async def _load(self) -> bool:
        try:
            view = await asyncio.to_thread(self.source.load)
        except Exception as error:  # noqa: BLE001 - 数据源任意异常都不应中断界面。
            self._view = None
            self._loaded_at = time.monotonic()
            self.last_error = f"{type(error).__name__}: {error}"
            self._render_list()
            self._set_status(i18n.t("cli.tui.docs.status_load_failed", error=self.last_error))
            self._sync_actions()
            return False
        self._view = view
        self._loaded_at = time.monotonic()
        self.last_error = ""
        known = {package.key for package in view.packages}
        self._selected &= known
        if self._selected_key not in known:
            self._selected_key = None
        # 构建记录存在即视为已有可预览站点。本会话内的成功构建另由 _built 标记。
        self._built = self._built or view.build is not None
        self.last_result = i18n.t("cli.tui.docs.status_loaded", count=len(view.packages))
        self._render_list()
        self._set_status(self.last_result)
        if self.display and self.app.focused is self:
            self.focus_primary()
        return True

    def _is_built(self) -> bool:
        build = self._view.build if self._view else None
        return self._built or build is not None

    # endregion

    # region 渲染（仅读取缓存）

    def _list_inner_width(self, list_view: compat.ListView) -> int:
        try:
            outer = compat.widget_cells(list_view)[0]
        except Exception:  # noqa: BLE001 - 未挂载时按保守宽度排版。
            return 36
        return max(outer - 4, 8)

    def _layout(self, inner_width: int) -> DocsLayout:
        packages = self.visible_packages
        key_width = max(min(compat.column_width(package.key for package in packages), 18, inner_width - 16), 6)
        version_width = min(max(compat.column_width(package.version or "-" for package in packages), 5), 8)
        group_width = min(compat.column_width(package.group for package in packages), 10)
        fixed = 2 + key_width + 1 + version_width + 1 + 4 + 1
        title_width = max(inner_width - fixed, 0)
        if group_width and title_width - group_width - 1 >= 8:
            title_width -= group_width + 1
        else:
            group_width = 0
        if title_width < 6:
            key_width = max(inner_width - (2 + version_width + 1 + 4 + 1 + 1), 4)
            fixed = 2 + key_width + 1 + version_width + 1 + 4 + 1
            title_width = max(inner_width - fixed, 0)
        return DocsLayout(key_width, version_width, title_width, group_width)

    def _row_text(self, package: DocsPackageRow, layout: DocsLayout) -> str:
        marked = "✓" if package.key in self._selected else " "
        version = compat.fit_cells(package.version or "-", layout.version_width)
        pages_cell = f"{len(package.pages):>3}"
        title = compat.truncate_cells(package.display_title, layout.title_width)
        key = compat.fit_cells(package.key, layout.key_width)
        row = f"{marked} {key} {version} {pages_cell} {title}"
        if layout.group_width:
            row = f"{row} {compat.fit_cells(package.group or '-', layout.group_width)}"
        return row.rstrip()

    def _render_list(self) -> None:
        packages = self.visible_packages
        try:
            list_view = self.query_one("#docs-list", compat.ListView)
        except Exception:  # noqa: BLE001 - 未挂载时跳过渲染。
            return
        inner_width = self._list_inner_width(list_view)
        layout = self._layout(inner_width)
        rows = [self._row_text(package, layout) for package in packages]
        self._render_columns(layout, inner_width)
        compat.rebuild_rows(list_view, rows, self._index_for_key(packages))
        self._rendered_rows = tuple(rows)
        self._sync_count(packages)
        self._sync_detail()
        self._sync_actions()

    def _render_columns(self, layout: DocsLayout, inner_width: int) -> None:
        # 表头与数据行共用列宽配置，保证窄屏幕终端隐藏分组列后仍对齐。
        cells = [
            f"  {compat.fit_cells(i18n.t('cli.tui.docs.column_key'), layout.key_width)}",
            compat.fit_cells(i18n.t("cli.tui.docs.column_version"), layout.version_width),
            f"{i18n.t('cli.tui.docs.column_pages'):>3}",
            compat.fit_cells(i18n.t("cli.tui.docs.column_title"), layout.title_width),
        ]
        if layout.group_width:
            cells.append(compat.fit_cells(i18n.t("cli.tui.docs.column_group"), layout.group_width))
        text = compat.truncate_cells(" ".join(cells), inner_width).rstrip()
        self._columns_rendered = text
        self.query_one("#columns", compat.Static).update(compat.plain_text(text))

    def _index_for_key(self, packages: Sequence[DocsPackageRow]) -> int:
        if not packages:
            return 0
        if self._selected_key is not None:
            for index, package in enumerate(packages):
                if package.key == self._selected_key:
                    return index
        return 0

    def _sync_count(self, packages: Sequence[DocsPackageRow]) -> None:
        text = i18n.t("cli.tui.docs.count", shown=len(packages), total=len(self.packages))
        if self._selected:
            text = f"{text}{i18n.t('cli.common.clause_separator')}{i18n.t('cli.tui.docs.selected', count=len(self._selected))}"
        self.query_one("#count", compat.Static).update(compat.plain_text(text))

    def _build_text(self) -> str:
        build = self._view.build if self._view else None
        if not build:
            return i18n.t("cli.tui.common.none")
        at = _text(build.get("generated_at")) or i18n.t("cli.tui.common.unknown")
        packages = build.get("packages")
        count = len(packages) if isinstance(packages, (list, tuple)) else 0
        return i18n.t("cli.tui.docs.build_value", at=at, count=count)

    def _deploy_text(self) -> str:
        deploys = self._view.deploys if self._view else ()
        if not deploys:
            return i18n.t("cli.tui.common.none")
        latest = deploys[-1]
        at = _text(latest.get("at")) or i18n.t("cli.tui.common.unknown")
        target = _text(latest.get("target")) or "-"
        status = _text(latest.get("status")) or "-"
        return i18n.t("cli.tui.docs.deploy_value", at=at, target=target, status=status)

    def _toolchain_text(self) -> str:
        info = self._view.toolchain if self._view else None
        if info is None:
            return i18n.t("cli.tui.common.unknown")
        if not info.ready:
            return i18n.t("cli.tui.docs.toolchain_missing", detail=info.detail or info.node or "-")
        return i18n.t("cli.tui.docs.toolchain_ready", node=info.node_version or "-", npm=info.npm_version or "-")

    def _sync_detail(self) -> None:
        package = self.selected_package
        if package is None:
            if not self.packages:
                hint = i18n.t("cli.tui.docs.empty")
            elif not self.visible_packages:
                hint = i18n.t("cli.tui.docs.no_match")
            else:
                hint = i18n.t("cli.tui.docs.detail_placeholder")
            self._detail_rendered = hint
            self.query_one("#detail", compat.Static).update(compat.plain_text(hint))
            return
        self._selected_key = package.key
        none = i18n.t("cli.tui.common.none")
        rows = [
            (i18n.t("cli.tui.docs.field_title"), package.display_title),
            (i18n.t("cli.tui.docs.field_summary"), package.summary or none),
            (i18n.t("cli.tui.docs.field_dist"), package.dist or none),
            (i18n.t("cli.tui.docs.version"), package.version or i18n.t("cli.tui.common.unknown")),
            (i18n.t("cli.tui.docs.group"), package.group or i18n.t("cli.tui.common.undeclared")),
            (i18n.t("cli.tui.docs.category"), package.category or none),
            (i18n.t("cli.tui.docs.pages"), i18n.t("cli.tui.docs.page_count", count=len(package.pages))),
            (i18n.t("cli.tui.docs.doc_path"), package.doc_path or none),
            (
                i18n.t("cli.tui.docs.editable"),
                i18n.t("cli.tui.docs.yes") if package.editable else i18n.t("cli.tui.docs.no"),
            ),
            (i18n.t("cli.tui.docs.build_state"), self._build_text()),
            (i18n.t("cli.tui.docs.deploy_state"), self._deploy_text()),
            (i18n.t("cli.tui.docs.toolchain"), self._toolchain_text()),
        ]
        lines = compat.align_rows(rows, gap=2)
        lines.append("")
        if package.pages:
            lines.append(i18n.t("cli.tui.docs.pages_list", count=len(package.pages)))
            for page in package.pages:
                lines.append("  " + i18n.t("cli.tui.docs.page_line", title=page.display_title, path=page.path))
        else:
            lines.append(i18n.t("cli.tui.docs.no_pages"))
        warnings = self._view.warnings if self._view else ()
        if warnings:
            lines.append("")
            lines.extend(i18n.t("cli.tui.docs.warning", message=message) for message in warnings)
        text = "\n".join(lines)
        self._detail_rendered = text
        self.query_one("#detail", compat.Static).update(compat.plain_text(text))

    def _sync_actions(self) -> None:
        try:
            for button_id in ("build", "serve", "dev", "more", "refresh"):
                self.query_one(f"#{button_id}", compat.Button).disabled = self._busy
            # 预览按钮在启动与停止之间切换文字，键位不变。
            serve_label = "cli.tui.docs.action_stop" if self._serving else "cli.tui.docs.action_serve"
            self.query_one("#serve", compat.Button).label = compat.key_hint(i18n.t(serve_label), "p")
            dev_label = "cli.tui.docs.action_dev_stop" if self._dev else "cli.tui.docs.action_dev"
            self.query_one("#dev", compat.Button).label = compat.key_hint(i18n.t(dev_label), "e")
            self.query_one("#open", compat.Button).disabled = self._busy or not (self._serving or self._dev)
            self.query_one("#actions", compat.ButtonFlow).relayout()
        except Exception:  # noqa: BLE001 - 尚未挂载时无按钮可更新。
            return

    def _set_status(self, text: str) -> None:
        self._status_rendered = text
        self.last_result = text
        self.query_one("#status", compat.Static).update(compat.plain_text(text))

    def _set_log_visible(self, visible: bool) -> None:
        self._log_visible = visible
        self.query_one("#log-pane", compat.VerticalScroll).display = visible
        self._sync_log_toggle()

    def _sync_log_toggle(self) -> None:
        if not compat.mounted(self):
            return
        if self._log_visible:
            label = i18n.t("cli.tui.common.log_toggle_hide", count=len(self._log_lines))
        elif self._log_lines:
            label = i18n.t("cli.tui.common.log_toggle_show", count=len(self._log_lines))
        else:
            label = i18n.t("cli.tui.common.log_toggle_show_empty")
        self.query_one("#log-toggle", compat.Static).update(compat.plain_text(label))

    def _render_log(self) -> None:
        pane = self.query_one("#log-pane", compat.VerticalScroll)
        self.query_one("#log", compat.Static).update(compat.plain_text("\n".join(self._log_lines)))
        pane.scroll_end(animate=False)

    def _on_log_line(self, line: str) -> None:
        text = line.rstrip()
        if not text:
            return
        self._log_lines.append(text)
        if len(self._log_lines) > LOG_LINE_LIMIT:
            del self._log_lines[: len(self._log_lines) - LOG_LINE_LIMIT]
        self._sync_log_toggle()
        if self._log_visible:
            self._render_log()

    def on_resize(self, event: compat.events.Resize) -> None:
        """终端尺寸变化时仅按缓存重新排列。"""
        if self._view is not None:
            self._render_list()

    # endregion

    # region 交互。

    @compat.on(compat.Input.Changed, "#search")
    def _on_search_changed(self, event: compat.Input.Changed) -> None:
        self._confirm.reset()
        self._query = event.value
        self._render_list()

    @compat.on(compat.ListView.Highlighted)
    def _on_highlighted(self, event: compat.ListView.Highlighted) -> None:
        # 待确认的部署必须与当前选择无关，切换选中项时仍应重置状态以防误触。
        self._confirm.reset()
        self._sync_detail()

    @compat.on(compat.Button.Pressed)
    def _on_button_pressed(self, event: compat.Button.Pressed) -> None:
        button_id = event.button.id
        if button_id == "build":
            self.request_build()
        elif button_id == "serve":
            self.toggle_serve()
        elif button_id == "dev":
            self.toggle_dev()
        elif button_id == "open":
            self.open_preview()
        elif button_id == "more":
            self.request_more()
        elif button_id == "refresh":
            self.refresh_view(force=True)

    def set_query(self, value: str) -> None:
        """设置搜索框内容，等价于手动键入。"""
        self.query_one("#search", compat.Input).value = value

    def focus_search(self) -> None:
        """将焦点移至搜索框。"""
        self.query_one("#search", compat.Input).focus()

    def clear_search(self) -> None:
        """清空搜索框。已为空时聚焦列表。"""
        search = self.query_one("#search", compat.Input)
        if search.value:
            search.value = ""
            return
        self.query_one("#docs-list", compat.ListView).focus()

    def _notify_busy(self) -> None:
        compat.notify(
            self.app,
            i18n.t("cli.tui.common.busy_title"),
            severity="warning",
            title=i18n.t("cli.tui.docs.title"),
        )

    def _toolchain_blocker(self) -> str:
        view = self._view
        if view is None:
            return i18n.t("cli.tui.docs.status_loading")
        if view.toolchain.ready:
            return ""
        detail = view.toolchain.detail or view.toolchain.node or "-"
        return i18n.t("cli.tui.docs.toolchain_missing", detail=detail)

    def _start_task(self, status: str, task: Any, group: str) -> None:
        self._busy = True
        self._log_lines = []
        self._set_log_visible(True)
        self._render_log()
        self._sync_actions()
        self._set_status(status)
        self.run_worker(task, group=group, exclusive=True)

    def _finish_task(self, result: OperationResult, title: str) -> None:
        if result.detail and not self._log_lines:
            for line in result.detail.splitlines():
                self._on_log_line(line)
        self._render_log()
        if result.ok:
            self.last_result = result.message
            self._set_status(result.message)
            compat.notify(self.app, result.message, severity="information", title=title)
        else:
            self.last_error = result.detail or result.message
            self._set_status(result.message)
            compat.notify(self.app, result.message, severity="error", title=title)
        self._busy = False
        self._sync_actions()

    def request_build(self) -> None:
        """构建已选项中的包。无已选项时构建全部。"""
        if self._busy:
            self._notify_busy()
            return
        reason = self._toolchain_blocker()
        if reason:
            self._set_status(reason)
            compat.notify(self.app, reason, severity="warning", title=i18n.t("cli.tui.docs.action_build"))
            return
        keys = self.selected_keys
        label = i18n.t("cli.tui.common.list_separator").join(keys) or i18n.t("cli.tui.docs.all_packages")
        self._confirm.reset()
        self._start_task(
            i18n.t("cli.tui.docs.build_started", label=label),
            self._build(keys),
            "docs-build",
        )

    async def _build(self, keys: tuple[str, ...]) -> None:
        try:
            result = await self.source.build(keys, self._on_log_line)
        except Exception as error:  # noqa: BLE001 - 数据源异常转换为操作结果。
            result = OperationResult(
                False,
                i18n.t("cli.tui.docs.build_failed", detail=f"{type(error).__name__}: {error}"),
                "",
            )
        if result.ok:
            self._built = True
        self._finish_task(result, i18n.t("cli.tui.docs.action_build"))

    def request_sync_theme(self) -> None:
        """同步主题模板 submodule。"""
        if self._busy:
            self._notify_busy()
            return
        self._confirm.reset()
        self._start_task(
            i18n.t("cli.tui.docs.theme_sync_started"),
            self._run_theme_sync(),
            "docs-theme-sync",
        )

    async def _run_theme_sync(self) -> None:
        try:
            result = await self.source.sync_theme(self._on_log_line)
        except Exception as error:  # noqa: BLE001 - 数据源异常转换为操作结果。
            result = OperationResult(
                False,
                i18n.t("cli.tui.docs.theme_sync_failed", detail=f"{type(error).__name__}: {error}"),
                "",
            )
        self._finish_task(result, i18n.t("cli.tui.docs.action_sync_theme"))

    def request_install_dependencies(self) -> None:
        """安装主题所需的 Node 依赖。"""
        if self._busy:
            self._notify_busy()
            return
        self._confirm.reset()
        self._start_task(
            i18n.t("cli.tui.docs.deps_started"),
            self._run_dependency_install(),
            "docs-install-deps",
        )

    async def _run_dependency_install(self) -> None:
        try:
            result = await self.source.install_dependencies(self._on_log_line)
        except Exception as error:  # noqa: BLE001 - 数据源异常转换为操作结果。
            result = OperationResult(
                False,
                i18n.t("cli.tui.docs.deps_failed", detail=f"{type(error).__name__}: {error}"),
                "",
            )
        self._finish_task(result, i18n.t("cli.tui.docs.action_install_deps"))

    def toggle_serve(self) -> None:
        """启动或停止预览服务。"""
        if self._busy:
            self._notify_busy()
            return
        if self._serving:
            self.stop_preview()
            return
        reason = self._toolchain_blocker()
        if reason:
            self._set_status(reason)
            compat.notify(self.app, reason, severity="warning", title=i18n.t("cli.tui.docs.action_serve"))
            return
        if not self._is_built():
            self._set_status(i18n.t("cli.tui.docs.need_build"))
            compat.notify(
                self.app,
                i18n.t("cli.tui.docs.need_build"),
                severity="warning",
                title=i18n.t("cli.tui.docs.action_serve"),
            )
            return
        self._busy = True
        self._sync_actions()
        self._set_status(i18n.t("cli.tui.docs.serve_starting"))
        self.run_worker(self._start_server(), group="docs-serve", exclusive=True)

    async def _start_server(self) -> None:
        try:
            if self._dev:
                await self.source.stop_dev()
                self._dev = False
                self._dev_url = ""
            url = await self.source.start_server()
        except Exception as error:  # noqa: BLE001 - 数据源异常转换为操作结果。
            self._serving = False
            self._url = ""
            self.last_error = f"{type(error).__name__}: {error}"
            message = i18n.t("cli.tui.docs.serve_failed", detail=error)
            self._set_status(message)
            compat.notify(self.app, message, severity="error", title=i18n.t("cli.tui.docs.action_serve"))
        else:
            self._serving = True
            self._url = url
            # 启动期间页面可能已切换至其他页面，此时立即停止，避免残留无人管理的服务进程。
            if not self.display:
                await self._quiet_stop()
                self._serving = False
                self._url = ""
            else:
                message = i18n.t("cli.tui.docs.serve_ready", url=url)
                self._set_status(message)
                compat.notify(self.app, message, severity="information", title=i18n.t("cli.tui.docs.action_serve"))
        self._busy = False
        self._sync_detail()
        self._sync_actions()

    def stop_preview(self) -> None:
        """停止预览服务。未运行时仅更新状态。"""
        if self._busy:
            self._notify_busy()
            return
        if not self._serving:
            self._set_status(i18n.t("cli.tui.docs.server_stopped"))
            self._sync_actions()
            return
        self._busy = True
        self._sync_actions()
        self.run_worker(self._stop_server(), group="docs-serve", exclusive=True)

    async def _stop_server(self) -> None:
        try:
            await self.source.stop_server()
        except Exception as error:  # noqa: BLE001 - 停止失败仍需要重置界面状态。
            self.last_error = f"{type(error).__name__}: {error}"
        self._serving = False
        self._url = ""
        self._busy = False
        self._set_status(i18n.t("cli.tui.docs.server_stopped"))
        self._sync_detail()
        self._sync_actions()

    def open_preview(self) -> None:
        """在运行中的预览服务上打开浏览器。"""
        url = self.preview_url
        if not url:
            self._set_status(i18n.t("cli.tui.docs.need_serve"))
            return
        try:
            opened = webbrowser.open(url)
        except Exception as error:  # noqa: BLE001 - 浏览器调用失败仅作为状态展示。
            opened = False
            self.last_error = f"{type(error).__name__}: {error}"
        if opened:
            self._set_status(i18n.t("cli.tui.docs.server_running", url=url))
            return
        self._set_status(i18n.t("cli.tui.docs.open_failed", detail=self.last_error or url))

    def toggle_dev(self) -> None:
        """启动或停止开发模式预览。"""
        if self._busy:
            self._notify_busy()
            return
        if self._dev:
            self.stop_dev()
            return
        reason = self._toolchain_blocker()
        if reason:
            self._set_status(reason)
            compat.notify(self.app, reason, severity="warning", title=i18n.t("cli.tui.docs.action_dev"))
            return
        self._start_task(i18n.t("cli.tui.docs.dev_started"), self._start_dev(), "docs-dev")

    async def _start_dev(self) -> None:
        try:
            if self._serving:
                await self.source.stop_server()
                self._serving = False
                self._url = ""
            url = await self.source.start_dev(self._on_dev_event)
        except Exception as error:  # noqa: BLE001 - 数据源异常转换为状态展示。
            self._dev = False
            self._dev_url = ""
            self.last_error = f"{type(error).__name__}: {error}"
            message = i18n.t("cli.tui.docs.dev_failed", detail=error)
            self._set_status(message)
            compat.notify(self.app, message, severity="error", title=i18n.t("cli.tui.docs.action_dev"))
        else:
            self._dev = True
            self._dev_url = url
            # 启动期间页面可能已切换至其他页面，此时立即停止，避免残留无人管理的服务进程。
            if not self.display:
                await self._quiet_stop_dev()
                self._dev = False
                self._dev_url = ""
            else:
                message = i18n.t("cli.tui.docs.dev_ready", url=url)
                self._set_status(message)
                compat.notify(self.app, message, severity="information", title=i18n.t("cli.tui.docs.action_dev"))
        self._busy = False
        self._sync_detail()
        self._sync_actions()

    def _on_dev_event(self, event: Mapping[str, Any]) -> None:
        name = event.get("event")
        if name == "sync":
            count = int(event.get("written") or 0) + int(event.get("removed") or 0)
            self._dev_synced = count
            if count:
                self._on_log_line(i18n.t("cli.tui.docs.dev_synced", count=count))
            return
        if name == "stage":
            stage = str(event.get("stage") or "")
            key = (
                f"cli.docs.build.stage_{stage}"
                if stage in {"toolchain", "generate", "build"}
                else "cli.docs.dev.stage_server"
            )
            self._on_log_line(i18n.t(key))
            return
        if name == "warn":
            code = _text(event.get("code")) or "-"
            self._on_log_line(i18n.t(f"cli.docs.dev.warn.{code}", path=event.get("path", "-")))
            return
        if name == "error":
            self._on_log_line(i18n.t("cli.docs.dev.warn.sync_failed", detail=_event_detail(event.get("error"))))
            return
        if name == "ready":
            self._on_log_line(i18n.t("cli.tui.docs.dev_ready", url=event.get("url")))
            return
        if name == "exit":
            self._dev = False
            self._dev_url = ""
            message = i18n.t("cli.tui.docs.src_dev_exit", code=event.get("code"))
            self._set_status(message)
            self._sync_actions()
            return
        line = event.get("line")
        if line:
            self._on_log_line(str(line))

    def stop_dev(self) -> None:
        """停止开发模式预览。未运行时仅更新状态。"""
        if self._busy:
            self._notify_busy()
            return
        if not self._dev:
            self._set_status(i18n.t("cli.tui.docs.dev_stopped"))
            self._sync_actions()
            return
        self._busy = True
        self._sync_actions()
        self.run_worker(self._stop_dev(), group="docs-dev", exclusive=True)

    async def _stop_dev(self) -> None:
        try:
            await self.source.stop_dev()
        except Exception as error:  # noqa: BLE001 - 停止失败仍需要重置界面状态。
            self.last_error = f"{type(error).__name__}: {error}"
        self._dev = False
        self._dev_url = ""
        self._busy = False
        self._set_status(i18n.t("cli.tui.docs.dev_stopped"))
        self._sync_detail()
        self._sync_actions()

    async def _quiet_stop_dev(self) -> None:
        try:
            await self.source.stop_dev()
        except Exception:  # noqa: BLE001 - 退出路径上忽略停止失败。
            return

    def request_deploy(self) -> None:
        """弹出部署方式选择框。默认聚焦仅用于试运行的只读选项。"""
        if self._busy:
            self._notify_busy()
            return
        # 防抖窗口内忽略重复请求，避免叠加确认框。
        if not self._confirm.accept("deploy"):
            return
        compat.ask_choice(
            self.app,
            title=i18n.t("cli.tui.docs.deploy_title"),
            hint=i18n.t("cli.tui.docs.deploy_hint"),
            options=(
                (CHOICE_DRY_RUN, i18n.t("cli.tui.docs.deploy_dry_run")),
                (CHOICE_DEPLOY, i18n.t("cli.tui.docs.deploy_real")),
            ),
            cancel_label=i18n.t("cli.tui.docs.cancelled"),
            callback=self.start_deploy,
        )

    def start_deploy(self, choice: str | None) -> None:
        """按选择执行试运行或真实部署。

        :param choice: ``dry`` 仅统计，``deploy`` 发布。``None`` 表示取消。
        """
        # 关闭确认框后清除防抖记录，允许重新发起操作。
        self._confirm.reset()
        if choice not in (CHOICE_DRY_RUN, CHOICE_DEPLOY):
            self._set_status(i18n.t("cli.tui.docs.cancelled"))
            return
        if self._busy:
            self._notify_busy()
            return
        dry_run = choice == CHOICE_DRY_RUN
        label = i18n.t("cli.tui.docs.deploy_dry_run" if dry_run else "cli.tui.docs.deploy_real")
        self._busy = True
        self._sync_actions()
        self._set_status(i18n.t("cli.tui.docs.deploy_started", label=label))
        self.run_worker(self._deploy(dry_run), group="docs-deploy", exclusive=True)

    async def _deploy(self, dry_run: bool) -> None:
        label = i18n.t("cli.tui.docs.deploy_dry_run" if dry_run else "cli.tui.docs.deploy_real")
        try:
            result = await asyncio.to_thread(self.source.deploy, None, dry_run)
        except Exception as error:  # noqa: BLE001 - 数据源异常转换为操作结果。
            result = OperationResult(
                False,
                i18n.t("cli.tui.docs.deploy_failed", detail=f"{type(error).__name__}: {error}"),
                "",
            )
        if result.ok:
            self.last_result = result.message
            self._set_status(result.message)
            compat.notify(self.app, result.message, severity="information", title=label)
        else:
            self.last_error = result.detail or result.message
            self._set_status(i18n.t("cli.tui.docs.deploy_failed", detail=result.detail or result.message))
            compat.notify(self.app, result.message, severity="error", title=label)
        self._busy = False
        self._sync_actions()

    def reset_pending(self) -> None:
        """重置待确认状态。切换页面或该页状态发生变化时调用。"""
        self._confirm.reset()

    def dirty_note(self) -> str:
        """返回未结束的预览服务摘要，供退出与切换实例确认。"""
        url = self.preview_url
        if not url:
            return ""
        return i18n.t("cli.tui.docs.dirty_note", url=url)

    def on_hide(self, event: compat.events.Hide) -> None:
        """离开页面时停止预览服务，避免后台子进程残留。"""
        self._stop_in_background()

    def on_unmount(self) -> None:
        """卸载页面时停止预览服务。"""
        self._stop_in_background()

    def _stop_in_background(self) -> None:
        if not self._serving and not self._dev:
            return
        self._serving = False
        self._url = ""
        self._dev = False
        self._dev_url = ""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        loop.create_task(self._quiet_stop())
        loop.create_task(self._quiet_stop_dev())

    async def _quiet_stop(self) -> None:
        try:
            await self.source.stop_server()
        except Exception:  # noqa: BLE001 - 退出路径上忽略停止失败。
            return

    def action_refresh(self) -> None:
        """强制重新读取文档目录的键位动作。"""
        self.refresh_view(force=True)

    def action_focus_search(self) -> None:
        """聚焦搜索框的键位动作。"""
        self.focus_search()

    def action_toggle_select(self) -> None:
        """切换当前项选中状态的键位动作。"""
        package = self.selected_package
        if package is None:
            return
        self._confirm.reset()
        if package.key in self._selected:
            self._selected.discard(package.key)
        else:
            self._selected.add(package.key)
        self._render_list()

    def action_select_all(self) -> None:
        """选中当前可见全部文档包的键位动作。"""
        visible = self.visible_packages
        if not visible:
            return
        self._confirm.reset()
        self._selected.update(package.key for package in visible)
        self._render_list()

    def action_clear_selection(self) -> None:
        """清空已选文档包的键位动作。"""
        self._confirm.reset()
        if not self._selected:
            return
        self._selected.clear()
        self._render_list()

    def action_build(self) -> None:
        """构建选中包或全部包的键位动作。"""
        self.request_build()

    def action_more(self) -> None:
        """打开低频操作菜单的键位动作。"""
        self.request_more()

    def request_more(self) -> None:
        """弹出低频操作菜单，提供部署、同步主题、安装依赖与任务日志。"""
        if self._busy:
            self._notify_busy()
            return
        if not self._confirm.accept("more"):
            return
        log_label = "cli.tui.docs.more_log_hide" if self._log_visible else "cli.tui.docs.more_log_show"
        compat.ask_choice(
            self.app,
            title=i18n.t("cli.tui.docs.more_title"),
            hint=i18n.t("cli.tui.docs.more_hint"),
            options=(
                ("deploy", i18n.t("cli.tui.docs.action_deploy")),
                ("sync_theme", i18n.t("cli.tui.docs.action_sync_theme")),
                ("install_deps", i18n.t("cli.tui.docs.action_install_deps")),
                ("log", i18n.t(log_label)),
            ),
            cancel_label=i18n.t("cli.tui.docs.cancel"),
            callback=self._on_more_chosen,
        )

    def _on_more_chosen(self, choice: str | None) -> None:
        self._confirm.reset()
        if choice == "deploy":
            self.request_deploy()
        elif choice == "sync_theme":
            self.request_sync_theme()
        elif choice == "install_deps":
            self.request_install_dependencies()
        elif choice == "log":
            self.toggle_log()

    def toggle_log(self) -> None:
        """切换任务日志窗口显示状态。"""
        self._set_log_visible(not self._log_visible)
        if self._log_visible:
            self._render_log()

    def action_toggle_log(self) -> None:
        """展开或收起日志窗口的键位动作。"""
        self.toggle_log()

    def on_click(self, event: compat.events.Click) -> None:
        """点击状态栏或日志切换提示时展开或收起日志窗口。"""
        widget = getattr(event, "widget", None)
        if widget is None:
            return
        if getattr(widget, "id", None) in {"status-row", "status", "log-toggle"}:
            self.toggle_log()

    def action_dev(self) -> None:
        """启动或停止开发模式预览的键位动作。"""
        self.toggle_dev()

    def action_serve(self) -> None:
        """启动或停止预览服务的键位动作。"""
        self.toggle_serve()

    def action_open(self) -> None:
        """在浏览器中打开预览地址的键位动作。"""
        self.open_preview()

    def action_clear_search(self) -> None:
        """清空搜索框的键位动作。"""
        self.clear_search()

    # endregion

    async def wait_for_idle(self) -> None:
        """等待该页发起的后台任务结束，供自动化检查与脚本使用。"""
        await compat.wait_for_idle(self.app, lambda: self._busy)
