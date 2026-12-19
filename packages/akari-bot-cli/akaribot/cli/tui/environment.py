from __future__ import annotations

import asyncio
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from akaribot.cli import i18n
from akaribot.cli.tui import _compat as compat
from akaribot.cli.tui import layout_tree
from akaribot.cli.tui.client import (
    CliClient,
    CliClientError,
    OperationResult,
    invalidate_registry_cache,
    open_local_instance,
)

# 虚拟环境操作包含依赖解析与安装过程，超时上限高于状态查询。
ACTION_TIMEOUT_SECONDS = 1800.0
QUERY_TIMEOUT_SECONDS = 120.0
MODE_MANAGED = "managed"
MODE_EXTERNAL = "external"


MARK_RECORDED = "●"
MARK_PLAIN = "○"

# save 模式同时更新实例清单，once 模式仅更改当前环境。
SAVE_MODES = ("save", "once")
# 预览记录使用独立后缀，以区分实际执行。
DRY_RUN_SUFFIX = ":dry-run"

GROUP_MODULE = "akaribot.modules"
GROUP_ADAPTER = "akaribot.adapters"

_ENVIRONMENT_WORKSPACE_ID = "page-environment"
_ENVIRONMENT_DEFAULT_TREE: layout_tree.DockNode = layout_tree.DockSplit(
    "env-root",
    "y",
    0.34,
    layout_tree.DockLeaf("overview"),
    layout_tree.DockLeaf("packages"),
    fixed_first=9,
)
_ENVIRONMENT_NARROW_TREE: layout_tree.DockNode = layout_tree.DockSplit(
    "env-root",
    "y",
    0.32,
    layout_tree.DockLeaf("overview"),
    layout_tree.DockLeaf("packages"),
    fixed_first=6,
)


@dataclass(frozen=True)
class EnvironmentPackage:
    """环境中的包或清单中的未安装记录。

    :param dist: 分发名。
    :param version: 版本。
    :param editable: 是否为可编辑安装。
    :param recorded: 是否记录在实例清单中。
    :param akari: 是否属于 AkariBot 包。
    :param groups: 该包提供的入口点分组。
    :param requires: 包元数据中的依赖声明。
    :param url: 直接引用的来源地址。
    :param installed: 是否已安装。``False`` 表示仅有清单记录。
    """

    dist: str
    version: str = ""
    editable: bool = False
    recorded: bool = False
    akari: bool = False
    groups: tuple[str, ...] = ()
    requires: tuple[str, ...] = ()
    url: str = ""
    installed: bool = True

    @property
    def tag_keys(self) -> tuple[str, ...]:
        """按显示顺序返回标记文案键。"""
        keys: list[str] = []
        if GROUP_MODULE in self.groups:
            keys.append("cli.tui.environment.tag_module")
        if GROUP_ADAPTER in self.groups:
            keys.append("cli.tui.environment.tag_adapter")
        if self.akari and not keys:
            keys.append("cli.tui.environment.tag_akari")
        if not self.installed:
            keys.append("cli.tui.environment.tag_missing")
        if self.editable:
            keys.append("cli.tui.environment.tag_editable")
        return tuple(keys)

    @property
    def tags_text(self) -> str:
        """返回标记列的文本。"""
        separator = i18n.t("cli.common.list_separator")
        return separator.join(i18n.t(key) for key in self.tag_keys)

    def row_text(self, layout: EnvironmentLayout) -> str:
        """返回列表行文本。

        :param layout: 表头与数据行共用的列宽配置。
        """
        mark = MARK_RECORDED if self.recorded else MARK_PLAIN
        name = compat.fit_cells(self.dist, layout.name_width)
        version = compat.fit_cells(self.version or "-", layout.version_width)
        row = f"{mark} {name} {version}"
        if not layout.tag_width:
            return row.rstrip()
        return f"{row} {compat.fit_cells(self.tags_text, layout.tag_width)}".rstrip()


@dataclass(frozen=True)
class EnvironmentLayout:
    """包列表的列宽配置。

    :param name_width: 名称列宽。
    :param version_width: 版本列宽。
    :param tag_width: 标记列宽。``0`` 表示隐藏该列。
    """

    name_width: int
    version_width: int
    tag_width: int


@dataclass(frozen=True)
class EnvironmentState:
    """一次环境快照。

    :param mode: ``managed``（托管 venv）或 ``external``（当前解释器）。
    :param python: 当前生效的解释器。
    :param venv_dir: 托管 venv 的目标目录。
    :param ready: 解释器是否存在。
    :param packages: 环境中已安装的包。读取失败时为 ``None``。
    :param core_version: core 版本号。
    :param error: 读取失败的原因。
    :param requirements: 实例清单中的运行库依赖声明。
    """

    mode: str = ""
    python: str = ""
    venv_dir: str = ""
    ready: bool = False
    packages: tuple[EnvironmentPackage, ...] | None = None
    core_version: str = ""
    error: str = ""
    requirements: tuple[str, ...] = ()

    def mode_text(self) -> str:
        """返回托管方式的说明。"""
        if self.mode == MODE_MANAGED:
            return i18n.t("cli.tui.environment.mode_managed", venv=self.venv_dir or "-")
        if self.mode == MODE_EXTERNAL:
            return i18n.t("cli.tui.environment.mode_external")
        return i18n.t("cli.tui.environment.mode_unknown")

    def package_count(self) -> int:
        """返回已安装的依赖包数量。读取失败时为 ``-1``。"""
        return -1 if self.packages is None else len(self.packages)

    def count_text(self) -> str:
        """返回已安装依赖包数量的展示文本。"""
        if self.error:
            return i18n.t("cli.tui.environment.value_unknown")
        if self.packages is None:
            return i18n.t("cli.tui.environment.probe_failed")
        return i18n.t("cli.tui.environment.package_count", count=len(self.packages))

    def requirement_text(self) -> str:
        """返回清单记录的运行库说明。"""
        if not self.requirements:
            return i18n.t("cli.tui.environment.requirements_none")
        return i18n.t("cli.tui.environment.requirement_count", count=len(self.requirements))

    def rows(self) -> tuple[EnvironmentPackage, ...]:
        """返回已安装包与清单记录的合并集合。"""
        packages = list(self.packages or ())
        known = {package.dist.casefold() for package in packages}
        for spec in self.requirements:
            name = recorded_name(spec)
            if not name or name.casefold() in known:
                continue
            packages.append(EnvironmentPackage(dist=name, version=spec, recorded=True, installed=False))
        return tuple(sorted(packages, key=lambda package: package.dist))


def recorded_name(spec: str) -> str:
    """提取清单记录中的包名。无法解析时返回空字符串。"""
    text = str(spec).split(" @ ", 1)[0].strip()
    for separator in ("==", ">=", "<=", "!=", "~=", ">", "<", "["):
        text = text.split(separator, 1)[0]
    text = text.strip()
    return "" if not text or "://" in text else text


def requirement_matches(spec: str, name: str) -> bool:
    """判断依赖声明是否匹配指定包名。"""
    wanted = name.strip().casefold()
    return bool(wanted) and recorded_name(spec).casefold() == wanted


def _needs_dist(requirement: str) -> str:
    text = requirement.split(";", 1)[0]
    for separator in ("==", ">=", "<=", "!=", "~=", ">", "<", "[", "(", " "):
        text = text.split(separator, 1)[0]
    return text.strip().casefold()


class EnvironmentSourceError(RuntimeError):
    """数据源不可用（子进程缺失、输出不是 JSON 或读取超时）。"""


@runtime_checkable
class EnvironmentSource(Protocol):
    """环境状态与操作的数据源接口。"""

    def state(self) -> EnvironmentState:
        """返回环境快照。"""

    def running(self) -> bool | None:
        """返回实例是否正在运行。检查失败时返回 ``None``。"""

    def action(self, kind: str, *, dry_run: bool = False) -> OperationResult:
        """执行 ``adopt`` / ``release`` / ``recreate``。``dry_run`` 为 ``True`` 时仅预览计划。"""

    def add_package(self, spec: str, *, save: bool, upgrade: bool = False) -> OperationResult:
        """安装运行库。``save`` 为 ``True`` 时同时写入实例清单。"""

    def remove_package(self, dist: str, *, save: bool) -> OperationResult:
        """卸载运行库。``save`` 为 ``True`` 时同时删除清单记录。"""


@dataclass(frozen=True)
class PackageCall:
    """静态数据源记录的包安装或卸载操作。

    :param kind: ``add`` 或 ``remove``。
    :param target: 依赖声明或分发名。
    :param save: 是否写入实例清单。
    :param upgrade: 是否允许升级已安装版本。
    """

    kind: str
    target: str
    save: bool
    upgrade: bool = False


class StaticEnvironmentSource:
    """用于测试的静态数据源。

    :param state: ``state`` 的返回值。
    :param running: ``running`` 的返回值。
    :param action_result: ``action`` 的返回值，默认为成功。
    :param package_result: ``add_package`` / ``remove_package`` 的返回值，默认为成功。
    """

    def __init__(
        self,
        state: EnvironmentState | None = None,
        *,
        running: bool | None = False,
        action_result: OperationResult | None = None,
        package_result: OperationResult | None = None,
    ) -> None:
        self._state = state or EnvironmentState(
            mode=MODE_MANAGED,
            python="/tmp/inst/.venv/bin/python",
            venv_dir="/tmp/inst/.venv",
            ready=True,
            packages=(
                EnvironmentPackage("akari-bot-core", "0.1.0", akari=True),
                EnvironmentPackage("akari-bot-module-wiki", "0.2.0", editable=True, akari=True),
                EnvironmentPackage("httpx", "0.28.1"),
                EnvironmentPackage("certifi", "2025.1.31"),
            ),
            core_version="0.1.0",
        )
        self._running = running
        self._action_result = action_result or OperationResult(
            True, i18n.t("cli.tui.environment.stub_action_ok"), "stub"
        )
        self._package_result = package_result or OperationResult(
            True, i18n.t("cli.tui.environment.stub_action_ok"), "stub"
        )
        self.calls = {"state": 0, "running": 0, "action": 0, "package": 0}
        self.actions: list[str] = []
        self.package_calls: list[PackageCall] = []

    def state(self) -> EnvironmentState:
        """参见 :meth:`EnvironmentSource.state`。"""
        self.calls["state"] += 1
        return self._state

    def running(self) -> bool | None:
        """参见 :meth:`EnvironmentSource.running`。"""
        self.calls["running"] += 1
        return self._running

    def action(self, kind: str, *, dry_run: bool = False) -> OperationResult:
        """参见 :meth:`EnvironmentSource.action`。"""
        self.calls["action"] += 1
        self.actions.append(f"{kind}{DRY_RUN_SUFFIX}" if dry_run else kind)
        return self._action_result

    def add_package(self, spec: str, *, save: bool, upgrade: bool = False) -> OperationResult:
        """参见 :meth:`EnvironmentSource.add_package`。"""
        self.calls["package"] += 1
        self.package_calls.append(PackageCall("add", spec, save, upgrade))
        return self._package_result

    def remove_package(self, dist: str, *, save: bool) -> OperationResult:
        """参见 :meth:`EnvironmentSource.remove_package`。"""
        self.calls["package"] += 1
        self.package_calls.append(PackageCall("remove", dist, save))
        return self._package_result

    def set_state(self, state: EnvironmentState) -> None:
        """替换模拟对象返回的快照。"""
        self._state = state


class SubprocessEnvironmentSource:
    """通过 ``akaribot`` 子进程读取环境状态并执行操作。

    :param root: 实例根目录，默认按 ``AKARI_INSTANCE_DIR`` 与向上查找定位。
    :param query_timeout: 查询类调用的超时秒数。
    :param action_timeout: 环境操作的超时秒数。
    :param runner: 子进程执行函数，签名与 :func:`subprocess.run` 相同，可供测试注入。
    """

    def __init__(
        self,
        *,
        root: Path | str | None = None,
        query_timeout: float = QUERY_TIMEOUT_SECONDS,
        action_timeout: float = ACTION_TIMEOUT_SECONDS,
        runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
    ) -> None:
        self.query_timeout = query_timeout
        self.action_timeout = action_timeout
        self.calls = {"state": 0, "running": 0, "action": 0, "package": 0}
        self._client = CliClient(root=root, timeout=query_timeout, runner=runner)

    @property
    def root(self) -> Path:
        """返回实例根目录，依次采用指定路径、当前实例或自动定位结果。"""
        return self._client.root

    def state(self) -> EnvironmentState:
        """参见 :meth:`EnvironmentSource.state`。"""
        self.calls["state"] += 1
        if self._client.is_local:
            return self._local_state()
        payload = self._invoke(("venv", "status", "--json"), timeout=self.query_timeout)
        packages = payload.get("installed")
        parsed: tuple[EnvironmentPackage, ...] | None = None
        if isinstance(packages, Sequence) and not isinstance(packages, str | bytes):
            parsed = tuple(
                EnvironmentPackage(
                    dist=str(item.get("dist") or ""),
                    version=str(item.get("version") or ""),
                    editable=bool(item.get("editable")),
                    recorded=bool(item.get("recorded")),
                    akari=bool(item.get("akari")),
                    groups=tuple(str(group) for group in item.get("groups") or ()),
                    requires=tuple(str(need) for need in item.get("requires") or ()),
                    url=str(item.get("url") or ""),
                )
                for item in packages
                if isinstance(item, Mapping) and item.get("dist")
            )
        requirements = payload.get("requirements")
        return EnvironmentState(
            mode=str(payload.get("mode") or ""),
            python=str(payload.get("python") or ""),
            venv_dir=str(payload.get("venv_dir") or ""),
            ready=bool(payload.get("exists")),
            packages=parsed,
            core_version=str(payload.get("core_version") or ""),
            error=str(payload.get("error") or ""),
            requirements=tuple(str(spec) for spec in requirements) if isinstance(requirements, list) else (),
        )

    def _local_state(self) -> EnvironmentState:
        from akaribot.cli import venv as engine

        try:
            target = open_local_instance(self.root)
            state = engine.venv_status(target)
        except Exception as error:  # noqa: BLE001 - 本机环境检查失败时统一转换为数据源异常。
            raise EnvironmentSourceError(str(error)) from error
        recorded = engine.requirement_names(state.requirements)
        parsed: tuple[EnvironmentPackage, ...] | None = None
        if state.installed is not None:
            parsed = tuple(
                EnvironmentPackage(
                    dist=info.dist,
                    version=info.version,
                    editable=info.editable,
                    recorded=info.dist in recorded,
                    akari=engine.is_akari_dist(info),
                    groups=tuple(sorted({key.split("|", 1)[0] for key in info.entry_points})),
                    requires=tuple(info.requires),
                    url=info.url,
                )
                for info in sorted(state.installed.values(), key=lambda item: item.dist)
                if info.dist
            )
        return EnvironmentState(
            mode=state.mode,
            python=str(state.python),
            venv_dir=str(state.venv_dir),
            ready=state.exists,
            packages=parsed,
            core_version=state.core_version,
            error=state.error,
            requirements=tuple(state.requirements),
        )

    def running(self) -> bool | None:
        """通过锁文件读取实例运行状态。"""
        self.calls["running"] = self.calls.get("running", 0) + 1
        if self._client.is_local:
            try:
                return bool(open_local_instance(self.root).is_running())
            except Exception:  # noqa: BLE001 - 状态检查异常时返回 None 表示未知状态。
                return None
        try:
            payload = self._invoke(("run", "--status", "--json"), timeout=self.query_timeout)
        except EnvironmentSourceError:
            return None
        return bool(payload.get("running"))

    def action(self, kind: str, *, dry_run: bool = False) -> OperationResult:
        """参见 :meth:`EnvironmentSource.action`。界面通过传递 ``--yes`` 自动确认。"""
        self.calls["action"] = self.calls.get("action", 0) + 1
        label = i18n.t(f"cli.tui.environment.label_{kind}")
        args = ["venv", kind, "--yes"]
        if dry_run:
            args.insert(2, "--dry-run")
        result = self._run(args, label=label)
        if result.ok and not dry_run:
            invalidate_registry_cache(self.root)
        return result

    def add_package(self, spec: str, *, save: bool, upgrade: bool = False) -> OperationResult:
        """参见 :meth:`EnvironmentSource.add_package`。"""
        self.calls["package"] = self.calls.get("package", 0) + 1
        label = i18n.t("cli.tui.environment.label_add_package", spec=spec)
        args = ["venv", "add", spec, "--save" if save else "--no-save"]
        if upgrade:
            args.append("--upgrade")
        result = self._run(args, label=label)
        if result.ok:
            invalidate_registry_cache(self.root)
        return result

    def remove_package(self, dist: str, *, save: bool) -> OperationResult:
        """参见 :meth:`EnvironmentSource.remove_package`。"""
        self.calls["package"] = self.calls.get("package", 0) + 1
        label = i18n.t("cli.tui.environment.label_remove_package", dist=dist)
        result = self._run(("venv", "remove", dist, "--save" if save else "--no-save"), label=label)
        if result.ok:
            invalidate_registry_cache(self.root)
        return result

    def _run(self, args: Sequence[str], *, label: str) -> OperationResult:
        return self._client.run_operation(
            args,
            label=label,
            timeout=self.action_timeout,
            timeout_message=i18n.t(
                "cli.tui.environment.action_timeout", label=label, seconds=f"{self.action_timeout:g}"
            ),
            report_signal=True,
            signal_message=lambda sig: i18n.t("cli.tui.environment.action_signalled", label=label, signal=sig),
        )

    def _invoke(self, args: Sequence[str], *, timeout: float) -> dict[str, Any]:
        cmd = " ".join(args)
        try:
            payload = self._client.run_json(args, timeout=timeout, allow_nonzero=True, expect_mapping=True)
        except CliClientError as error:
            if error.kind == "timeout":
                raise EnvironmentSourceError(
                    i18n.t("cli.tui.environment.src_timeout", cmd=cmd, seconds=f"{timeout:g}")
                ) from error
            if error.kind == "empty":
                raise EnvironmentSourceError(
                    i18n.t("cli.tui.environment.src_exit_code", cmd=cmd, code=error.returncode)
                ) from error
            if error.kind == "bad_json":
                raise EnvironmentSourceError(i18n.t("cli.tui.environment.src_bad_json", error=error.cause)) from error
            if error.kind == "bad_payload":
                raise EnvironmentSourceError(i18n.t("cli.tui.environment.src_bad_payload")) from error
            raise EnvironmentSourceError(
                i18n.t("cli.tui.environment.src_oserror", cmd=cmd, error=error.cause or error)
            ) from error
        return dict(payload)


class EnvironmentPage(compat.StatusLogMixin, compat.Vertical):
    """环境页控件。

    :param source: 数据源，默认为 :class:`SubprocessEnvironmentSource`。
    :param cache_ttl: 快照缓存有效期（秒）。
    """

    DEFAULT_CSS = """
    EnvironmentPage {
        layout: vertical;
        height: 1fr;
    }
    EnvironmentPage #environment-body {
        height: 1fr;
    }
    EnvironmentPage #fields-pane {
        width: 1fr;
        height: 1fr;
        border: round $primary;
        padding: 0 1;
    }
    EnvironmentPage #fields {
        width: 1fr;
    }
    EnvironmentPage #search-row {
        height: 3;
        align-vertical: middle;
    }
    EnvironmentPage #package-search {
        width: 1fr;
    }
    EnvironmentPage #recorded-only {
        width: auto;
        margin: 0 0 0 1;
    }
    EnvironmentPage #count {
        height: 1;
        padding: 0 1;
        color: $text-muted;
    }
    EnvironmentPage #columns {
        height: 1;
        padding: 0 1;
        color: $text-muted;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    EnvironmentPage #package-list {
        height: 1fr;
        border: round $panel;
    }
    EnvironmentPage #package-list > ListItem {
        padding: 0 1;
    }
    EnvironmentPage #package-list Static {
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    EnvironmentPage #actions {
        height: auto;
        padding: 0 0 0 1;
    }
    EnvironmentPage.compact #actions Button {
        height: 1;
        min-height: 1;
        border: none;
        padding: 0 1;
        background: $panel;
        color: $text;
    }
    EnvironmentPage.compact #actions Button:hover {
        background: $primary 30%;
        color: $text;
    }
    EnvironmentPage.compact #actions Button:focus {
        background: $primary;
        color: $background;
        text-style: bold;
    }
    """ + compat.status_log_css("EnvironmentPage")

    BINDINGS = compat.bindings(
        ("r", "refresh", i18n.t("cli.tui.environment.bind_refresh")),
        ("slash", "focus_search", i18n.t("cli.tui.environment.bind_search")),
        ("i", "install_package", i18n.t("cli.tui.environment.bind_install")),
        ("u", "uninstall_package", i18n.t("cli.tui.environment.bind_uninstall")),
        ("m", "interpreter", i18n.t("cli.tui.environment.button_interpreter"), False),
        ("f", "toggle_recorded_only", i18n.t("cli.tui.environment.recorded_only"), False),
        ("l", "toggle_log", i18n.t("cli.tui.common.bind_toggle_log"), False),
        ("escape", "clear_search", i18n.t("cli.tui.environment.bind_clear_search"), False),
    )

    can_focus = True

    def __init__(
        self,
        source: EnvironmentSource | None = None,
        *,
        cache_ttl: float = 30.0,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self._activated = False
        self.source: EnvironmentSource = source if source is not None else SubprocessEnvironmentSource()
        self.cache_ttl = cache_ttl
        self.last_error: str = ""
        self.last_result: str = ""
        self._state = EnvironmentState()
        self._query = ""
        self._recorded_only = False
        self._busy = False
        self._running: bool | None = False
        self._gate = compat.PendingConfirm()
        self._pending_status: str = ""
        self._status_rendered: str = i18n.t("cli.tui.common.status_ready")
        self._loaded_at: float = 0.0
        self._rows: tuple[str, ...] = ()
        self._packages: tuple[EnvironmentPackage, ...] = ()
        self._columns_rendered: str = ""
        self._init_status_log()

    @property
    def rows(self) -> tuple[str, ...]:
        """返回最近一次渲染结果中的包列表行。"""
        return self._rows

    @property
    def column_text(self) -> str:
        """返回最近一次渲染结果中的表头行。"""
        return self._columns_rendered

    def compose(self) -> compat.ComposeResult:
        initial_tree = compat.load_page_layout(self, _ENVIRONMENT_WORKSPACE_ID, _ENVIRONMENT_DEFAULT_TREE)
        with compat.DockWorkspace(
            _ENVIRONMENT_WORKSPACE_ID,
            _ENVIRONMENT_DEFAULT_TREE,
            initial_tree=initial_tree,
            compact_min_width=70,
            compact_min_height=18,
            compact_hide_splitters=True,
            narrow_tree=_ENVIRONMENT_NARROW_TREE,
            narrow_width=70,
            on_layout_changed=self._on_layout_changed,
            id="environment-body",
        ):
            with compat.DockPane(
                "overview",
                i18n.t("cli.tui.dock.pane_env_overview"),
                min_width=24,
                min_height=5,
                id="pane-env-overview",
            ):
                with compat.VerticalScroll(id="fields-pane"):
                    yield compat.Static(
                        i18n.t("cli.tui.environment.fields_placeholder"),
                        id="fields",
                        markup=False,
                    )
            with compat.DockPane(
                "packages",
                i18n.t("cli.tui.dock.pane_env_packages"),
                min_width=24,
                min_height=10,
                id="pane-env-packages",
            ):
                with compat.Horizontal(id="search-row"):
                    yield compat.Input(
                        placeholder=i18n.t("cli.tui.environment.search_placeholder"),
                        id="package-search",
                    )
                    yield compat.Checkbox(i18n.t("cli.tui.environment.recorded_only"), id="recorded-only")
                yield compat.Static("", id="count", markup=False)
                yield compat.Static("", id="columns", markup=False)
                yield compat.ListView(id="package-list")
        # 包管理与解释器操作顺序排列，窄屏幕终端按可用宽度自动换行。
        yield compat.ButtonFlow(
            ("install", compat.key_hint(i18n.t("cli.tui.environment.button_install"), "i"), "primary"),
            ("uninstall", compat.key_hint(i18n.t("cli.tui.environment.button_uninstall"), "u"), "error"),
            ("interpreter", compat.key_hint(i18n.t("cli.tui.environment.button_interpreter"), "m")),
            ("refresh", compat.key_hint(i18n.t("cli.tui.environment.button_refresh"), "r")),
            id="actions",
        )
        yield from self.compose_status_log(i18n.t("cli.tui.common.status_ready"))

    def _on_layout_changed(self, tree: layout_tree.DockNode) -> None:
        compat.save_page_layout(self, _ENVIRONMENT_WORKSPACE_ID, tree, _ENVIRONMENT_DEFAULT_TREE)
        if compat.mounted(self):
            self.call_after_refresh(self._render_all)

    def on_mount(self) -> None:
        compat.set_text_selection(self, False)
        self._mount_status_log()
        self._sync_compact_buttons(self.size.height < 22)

    def activate(self) -> None:
        """首次显示时读取环境快照。"""
        if self._activated:
            return
        self._activated = True
        self.refresh_state(force=True)

    def focus_primary(self) -> None:
        """聚焦包列表。列表为空时聚焦页面容器。"""
        compat.focus_first(self, "#package-list")

    @property
    def state(self) -> EnvironmentState:
        """仅返回缓存中的环境快照。"""
        return self._state

    @property
    def status_text(self) -> str:
        """返回状态栏当前文本。"""
        return self._status_rendered

    @property
    def running(self) -> bool | None:
        """返回最近一次运行状态检查结果。"""
        return self._running

    @property
    def visible_packages(self) -> tuple[EnvironmentPackage, ...]:
        """返回按搜索词与过滤条件筛选后的包列表。"""
        packages = self._packages
        if self._recorded_only:
            packages = tuple(package for package in packages if package.recorded)
        needle = self._query.strip().casefold()
        if not needle:
            return packages
        return tuple(
            package for package in packages if needle in package.dist.casefold() or needle in package.url.casefold()
        )

    def selected_package(self) -> EnvironmentPackage | None:
        """返回列表中高亮的包记录。"""
        visible = self.visible_packages
        if not visible:
            return None
        try:
            list_view = self.query_one("#package-list", compat.ListView)
        except Exception:  # noqa: BLE001 - 未挂载时按无选中处理。
            return None
        index = compat.highlighted_index(list_view)
        if index is None or index >= len(visible):
            return None
        return visible[index]

    def action_refresh(self) -> None:
        self.reset_pending()
        self._pending_status = ""
        self.refresh_state(force=True)

    def action_focus_search(self) -> None:
        self.query_one("#package-search", compat.Input).focus()

    def action_install_package(self) -> None:
        self.request_install()

    def action_uninstall_package(self) -> None:
        self.request_uninstall()

    def action_interpreter(self) -> None:
        self.request_interpreter()

    def action_clear_search(self) -> None:
        """清空搜索词的键位动作，已为空时聚焦包列表。"""
        search = self.query_one("#package-search", compat.Input)
        if search.value:
            search.value = ""
            return
        self.query_one("#package-list", compat.ListView).focus()

    def set_query(self, value: str) -> None:
        """设置搜索词，等价于手动键入。"""
        self.query_one("#package-search", compat.Input).value = value

    def set_recorded_only(self, value: bool) -> None:
        """设置是否仅显示清单中的包。"""
        self.query_one("#recorded-only", compat.Checkbox).value = value

    def refresh_state(self, *, force: bool = False) -> None:
        """读取环境快照与运行状态。

        :param force: 为 ``True`` 时忽略缓存。
        """
        if not force and self._state.mode and self._cache_age() < self.cache_ttl:
            self._render_all()
            self._set_status(i18n.t("cli.tui.environment.status_cached", age=f"{self._cache_age():.1f}"))
            return
        self._set_status(i18n.t("cli.tui.environment.status_loading"))
        self.run_worker(self._load, group="environment-load", exclusive=True)

    async def _load(self) -> bool:
        try:
            state = await asyncio.to_thread(self.source.state)
            running = await asyncio.to_thread(self.source.running)
        except Exception as error:  # noqa: BLE001 - 数据源异常不应中断界面。
            self._loaded_at = time.monotonic()
            self.last_error = f"{type(error).__name__}: {error}"
            self._state = EnvironmentState(error=self.last_error)
            self._running = None
            self._render_all()
            self._set_status(i18n.t("cli.tui.environment.status_load_failed", error=self.last_error))
            self._sync_actions()
            return False
        self._state = state
        self._running = running
        self._loaded_at = time.monotonic()
        self.last_error = state.error
        self.last_result = i18n.t("cli.tui.environment.status_loaded", count=max(state.package_count(), 0))
        self._render_all()
        # 操作结束后的自动刷新必须保留待展示的操作结果或重启提示。
        self._set_status(self._pending_status or self.last_result)
        self._sync_actions()
        return True

    def _cache_age(self) -> float:
        return max(0.0, time.monotonic() - self._loaded_at)

    def request_interpreter(self) -> None:
        """弹出解释器菜单，仅列出当前托管方式可用的操作。"""
        kinds = [kind for kind in ("adopt", "release", "recreate") if not self._blocker(kind)]
        if not kinds:
            # 忙碌、运行中或托管方式未知时 3 项均不可用，原因相同。
            compat.notify(
                self.app,
                self._blocker("adopt"),
                severity="warning",
                title=i18n.t("cli.tui.environment.button_interpreter"),
            )
            return
        if not self._gate.accept("interpreter"):
            return
        compat.ask_choice(
            self.app,
            title=i18n.t("cli.tui.environment.interpreter_title"),
            hint=i18n.t("cli.tui.environment.interpreter_hint", mode=self._state.mode_text()),
            options=[(kind, i18n.t(f"cli.tui.environment.button_{kind}")) for kind in kinds],
            cancel_label=i18n.t("cli.tui.environment.cancel"),
            callback=self._on_interpreter_chosen,
        )

    def _on_interpreter_chosen(self, kind: str | None) -> None:
        self._gate.reset()
        if kind is None:
            self._set_status(i18n.t("cli.tui.environment.action_cancelled"))
            return
        self.request_action(kind)

    def request_action(self, kind: str) -> None:
        """请求解释器操作。重建需要输入确认，预览仅读取计划。

        :param kind: ``adopt`` / ``release`` / ``recreate``。
        """
        reason = self._blocker(kind)
        if reason:
            compat.notify(self.app, reason, severity="warning", title=i18n.t(f"cli.tui.environment.label_{kind}"))
            return
        label = i18n.t(f"cli.tui.environment.label_{kind}")
        gate_key = f"{kind}:{self._state.mode}"
        if not self._gate.accept(gate_key):
            return
        compat.ask_choice(
            self.app,
            title=i18n.t("cli.tui.environment.confirm_title", label=label),
            hint=i18n.t(f"cli.tui.environment.confirm_{kind}"),
            options=(
                ("run", i18n.t("cli.tui.environment.confirm_run")),
                ("dry", i18n.t("cli.tui.environment.confirm_dry_run")),
            ),
            cancel_label=i18n.t("cli.tui.environment.cancel"),
            callback=lambda choice, target=kind: self.start_action(target, choice),
        )

    def start_action(self, kind: str, choice: str | None) -> None:
        """按选择执行解释器操作。

        :param kind: ``adopt`` / ``release`` / ``recreate``。
        :param choice: ``run`` 请求执行，``dry`` 仅预览，``None`` 表示取消。
        """
        self._gate.reset()
        if choice not in ("run", "dry"):
            self._set_status(i18n.t("cli.tui.environment.action_cancelled"))
            return
        if kind == "recreate" and choice == "run":
            token = i18n.t("cli.tui.environment.recreate_token")
            compat.ask_text(
                self.app,
                title=i18n.t("cli.tui.environment.confirm_title", label=i18n.t("cli.tui.environment.label_recreate")),
                hint=i18n.t("cli.tui.environment.recreate_type_hint", path=self._state.venv_dir, token=token),
                placeholder=token,
                confirm_label=i18n.t("cli.tui.environment.confirm_run"),
                cancel_label=i18n.t("cli.tui.environment.cancel"),
                callback=lambda value: self._confirm_recreate(value, token),
            )
            return
        self._start_action(kind, dry_run=choice == "dry")

    def _confirm_recreate(self, value: str | None, token: str) -> None:
        if value != token:
            key = "action_cancelled" if value is None else "recreate_mismatch"
            self._set_status(i18n.t(f"cli.tui.environment.{key}"))
            return
        self._start_action("recreate", dry_run=False)

    def _start_action(self, kind: str, *, dry_run: bool) -> None:
        label = i18n.t(f"cli.tui.environment.label_{kind}")
        reason = self._blocker(kind)
        if reason:
            compat.notify(self.app, reason, severity="warning", title=label)
            return
        if dry_run:
            label = i18n.t("cli.tui.environment.label_dry_run", label=label)
        self._set_status(i18n.t("cli.tui.environment.calling", label=label))
        self.run_worker(self._operate(kind, label, dry_run=dry_run), group="environment-action", exclusive=True)

    def reset_pending(self) -> None:
        """重置该页面的待确认状态。切换页面或刷新时调用。"""
        self._gate.reset()

    def _blocker(self, kind: str) -> str:
        if self._busy:
            return i18n.t("cli.tui.common.busy_title")
        if self._running:
            return i18n.t("cli.tui.environment.running_blocked")
        mode = self._state.mode
        if mode not in (MODE_MANAGED, MODE_EXTERNAL):
            return i18n.t("cli.tui.environment.mode_missing")
        if kind == "adopt" and mode == MODE_MANAGED:
            return i18n.t("cli.tui.environment.already_managed")
        if kind in ("release", "recreate") and mode != MODE_MANAGED:
            return i18n.t("cli.tui.environment.not_managed")
        return ""

    async def _operate(self, kind: str, label: str, *, dry_run: bool = False) -> None:
        self._busy = True
        self._sync_actions()
        try:
            result = await asyncio.to_thread(self.source.action, kind, dry_run=dry_run)
        except Exception as error:  # noqa: BLE001 - 数据源异常转换为操作结果。
            result = OperationResult(
                False, i18n.t("cli.tui.common.failed_label", label=label), f"{type(error).__name__}: {error}"
            )
        self._finish(result, label)

    def request_install(self) -> None:
        """请求输入运行库依赖声明，并选择安装方式。"""
        reason = self._package_blocker()
        if reason:
            compat.notify(self.app, reason, severity="warning", title=i18n.t("cli.tui.environment.install_title"))
            return
        compat.ask_text(
            self.app,
            title=i18n.t("cli.tui.environment.install_title"),
            hint=i18n.t("cli.tui.environment.install_hint"),
            placeholder=i18n.t("cli.tui.environment.install_placeholder"),
            confirm_label=i18n.t("cli.tui.environment.install_confirm"),
            cancel_label=i18n.t("cli.tui.environment.cancel"),
            callback=self.on_install_spec_entered,
        )

    def on_install_spec_entered(self, spec: str | None) -> None:
        text = (spec or "").strip()
        if not text:
            self._set_status(i18n.t("cli.tui.environment.install_cancelled"))
            return
        options: list[tuple[str, str]] = [
            ("save", i18n.t("cli.tui.environment.install_to_manifest")),
            ("once", i18n.t("cli.tui.environment.install_to_env")),
        ]
        if self._installed_named(text):
            # 已安装的包额外提供升级选项，对应 CLI 的 `--upgrade` 参数。
            options.append(("upgrade", i18n.t("cli.tui.environment.install_upgrade")))
        compat.ask_choice(
            self.app,
            title=i18n.t("cli.tui.environment.install_target_title", spec=text),
            hint=i18n.t("cli.tui.environment.install_target_hint"),
            options=tuple(options),
            cancel_label=i18n.t("cli.tui.environment.cancel"),
            callback=lambda mode: self.start_install(text, mode),
        )

    def _installed_named(self, spec: str) -> bool:
        name = recorded_name(spec)
        if not name:
            return False
        wanted = name.casefold()
        return any(package.dist.casefold() == wanted for package in self._packages)

    def start_install(self, spec: str, mode: str | None) -> None:
        """按所选方式安装运行库。

        :param spec: 依赖声明。
        :param mode: ``save`` 同时写入清单，``once`` 仅安装至当前环境，``upgrade`` 升级并写入清单，``None`` 表示取消。
        """
        if mode not in (*SAVE_MODES, "upgrade"):
            self._set_status(i18n.t("cli.tui.environment.install_cancelled"))
            return
        upgrade = mode == "upgrade"
        label = i18n.t("cli.tui.environment.label_add_package", spec=spec)
        self._set_status(i18n.t("cli.tui.environment.calling", label=label))
        self.run_worker(
            self._package_operate("add", spec, mode != "once", label, upgrade=upgrade),
            group="environment-package",
            exclusive=True,
        )

    def request_uninstall(self) -> None:
        """确认并卸载选中的包，可选择是否保留清单记录。"""
        reason = self._package_blocker()
        if reason:
            compat.notify(self.app, reason, severity="warning", title=i18n.t("cli.tui.environment.bind_uninstall"))
            return
        package = self.selected_package()
        if package is None:
            self._set_status(i18n.t("cli.tui.environment.no_selection"))
            return
        if package.recorded:
            options: list[tuple[str, str]] = []
            if package.installed:
                options.append(("once", i18n.t("cli.tui.environment.uninstall_keep_record")))
            options.append(("save", i18n.t("cli.tui.environment.uninstall_drop_record")))
            compat.ask_choice(
                self.app,
                title=i18n.t("cli.tui.environment.uninstall_title", dist=package.dist),
                hint=i18n.t("cli.tui.environment.uninstall_hint"),
                options=tuple(options),
                cancel_label=i18n.t("cli.tui.environment.cancel"),
                callback=lambda mode: self.start_uninstall(package, mode),
            )
            return
        # 未记录在清单中的包仍会修改当前虚拟环境，卸载前必须确认。
        if not self._gate.accept(f"uninstall:{package.dist}"):
            return
        compat.ask_choice(
            self.app,
            title=i18n.t("cli.tui.environment.uninstall_title", dist=package.dist),
            hint=i18n.t("cli.tui.environment.uninstall_confirm", dist=package.dist),
            options=(("once", i18n.t("cli.tui.environment.uninstall_confirm_action")),),
            cancel_label=i18n.t("cli.tui.environment.cancel"),
            callback=lambda mode, target=package: self.start_uninstall(target, mode),
        )

    def start_uninstall(self, package: EnvironmentPackage, mode: str | None) -> None:
        """按所选方式卸载运行库。

        :param package: 目标记录。
        :param mode: ``save`` 同时删除清单记录，``once`` 仅从环境卸载。``None`` 表示取消。
        """
        if mode not in SAVE_MODES:
            self._set_status(i18n.t("cli.tui.environment.uninstall_cancelled"))
            return
        label = i18n.t("cli.tui.environment.label_remove_package", dist=package.dist)
        self._set_status(i18n.t("cli.tui.environment.calling", label=label))
        self.run_worker(
            self._package_operate("remove", package.dist, mode == "save", label),
            group="environment-package",
            exclusive=True,
        )

    def _package_blocker(self) -> str:
        # 包操作仅更改 site-packages，允许在实例运行期间执行。
        if self._busy:
            return i18n.t("cli.tui.common.busy_title")
        if self._state.mode not in (MODE_MANAGED, MODE_EXTERNAL) or not self._state.ready:
            reason = self._state.error or i18n.t("cli.tui.environment.probe_failed")
            return i18n.t("cli.tui.environment.package_blocked", reason=reason)
        return ""

    async def _package_operate(self, kind: str, target: str, save: bool, label: str, *, upgrade: bool = False) -> None:
        self._busy = True
        self._sync_actions()
        try:
            if kind == "add":
                result = await asyncio.to_thread(self.source.add_package, target, save=save, upgrade=upgrade)
            else:
                result = await asyncio.to_thread(self.source.remove_package, target, save=save)
        except Exception as error:  # noqa: BLE001 - 数据源异常转换为操作结果。
            result = OperationResult(
                False, i18n.t("cli.tui.common.failed_label", label=label), f"{type(error).__name__}: {error}"
            )
        self._finish(result, label)

    def _finish(self, result: OperationResult, label: str) -> None:
        self._busy = False
        if result.detail:
            self._append_log_block(result.detail, dedupe_last=True)
        if result.message:
            self._append_log_line(result.message, dedupe_last=True)
        if result.ok:
            self.last_result = result.message
            compat.notify(self.app, result.message, severity="information", title=label)
            if self._running:
                # 已导入的模块保留在进程中，更改包后需要重启实例才能生效。
                self._pending_status = i18n.t("cli.tui.environment.restart_needed", label=label)
        else:
            self.last_error = result.detail or result.message
            tail = result.detail.splitlines()[-1] if result.detail else i18n.t("cli.tui.common.no_output")
            self._pending_status = i18n.t("cli.tui.environment.action_failed", message=result.message, detail=tail)
            compat.notify(self.app, result.message, severity="error", title=label)
        self.refresh_state(force=True)

    def _render_all(self) -> None:
        self._packages = self._state.rows()
        self._render_fields()
        self._render_packages()

    def _render_fields(self) -> None:
        state = self._state
        rows = [
            (i18n.t("cli.tui.environment.field_mode"), state.mode_text()),
            (
                i18n.t("cli.tui.environment.field_python"),
                state.python or i18n.t("cli.tui.common.unknown"),
            ),
            (
                i18n.t("cli.tui.environment.field_core"),
                state.core_version or i18n.t("cli.tui.common.unknown"),
            ),
            (i18n.t("cli.tui.environment.field_packages"), state.count_text()),
            (i18n.t("cli.tui.environment.field_requirements"), state.requirement_text()),
            (
                i18n.t("cli.tui.environment.field_state"),
                i18n.t("cli.tui.environment.state_running")
                if self._running
                else i18n.t("cli.tui.environment.state_stopped")
                if self._running is False
                else i18n.t("cli.tui.common.unknown"),
            ),
            (i18n.t("cli.tui.environment.field_selected"), self._selected_text()),
        ]
        if state.error:
            rows.append((i18n.t("cli.tui.environment.field_error"), state.error))
        lines = compat.align_rows(rows, gap=2)
        width = self._inner_width()
        if width > 0:
            lines = [compat.truncate_cells(line, width) for line in lines]
        text = "\n".join(lines)
        self.query_one("#fields", compat.Static).update(compat.plain_text(text))

    def _selected_text(self) -> str:
        package = self.selected_package()
        if package is None:
            return i18n.t("cli.tui.environment.selected_none")
        parts = [f"{package.dist} {package.version}".strip()]
        dependents = self._dependents_of(package.dist)
        if dependents:
            separator = i18n.t("cli.common.list_separator")
            parts.append(i18n.t("cli.tui.environment.selected_depended_by", names=separator.join(dependents)))
        if package.url:
            parts.append(i18n.t("cli.tui.environment.selected_url", url=package.url))
        separator = i18n.t("cli.common.clause_separator")
        return separator.join(parts)

    def _dependents_of(self, dist: str) -> tuple[str, ...]:
        wanted = dist.strip().casefold()
        if not wanted:
            return ()
        found: list[str] = []
        for package in self._packages:
            if not package.akari or package.dist.strip().casefold() == wanted:
                continue
            if any(_needs_dist(need) == wanted for need in package.requires):
                found.append(package.dist)
        return tuple(found)

    def _layout(self, inner_width: int) -> EnvironmentLayout:
        packages = self.visible_packages
        name_width = max(min(compat.column_width(package.dist for package in packages), 32, inner_width - 18), 8)
        version_width = min(max(compat.column_width(package.version or "-" for package in packages), 5), 12)
        tag_width = min(compat.column_width(package.tags_text for package in packages), 24)
        # 窄屏幕终端优先隐藏标记列，保留包名宽度。
        if tag_width and name_width + version_width + tag_width + 5 > inner_width:
            tag_width = 0
        return EnvironmentLayout(name_width, version_width, tag_width)

    def _render_packages(self) -> None:
        list_view = self.query_one("#package-list", compat.ListView)
        packages = self.visible_packages
        inner_width = self._inner_width()
        layout = self._layout(inner_width)
        rows = tuple(package.row_text(layout) for package in packages)
        # clear() 异步移除旧行，顺序出错时高亮会停留在旧条目，由 _compat.rebuild_rows 统一重建。
        compat.rebuild_rows(list_view, rows, 0 if rows else None)
        self._rows = rows
        self._render_columns(layout, inner_width)
        self.query_one("#count", compat.Static).update(
            compat.plain_text(i18n.t("cli.tui.environment.status_pending", shown=len(rows), total=len(self._packages)))
        )
        self._render_fields()

    def _render_columns(self, layout: EnvironmentLayout, inner_width: int) -> None:
        cells = [
            f"  {compat.fit_cells(i18n.t('cli.tui.environment.column_name'), layout.name_width)}",
            compat.fit_cells(i18n.t("cli.tui.environment.column_version"), layout.version_width),
        ]
        if layout.tag_width:
            cells.append(compat.fit_cells(i18n.t("cli.tui.environment.column_tags"), layout.tag_width))
        text = compat.truncate_cells(" ".join(cells), inner_width).rstrip()
        self._columns_rendered = text
        self.query_one("#columns", compat.Static).update(compat.plain_text(text))

    def _inner_width(self) -> int:
        try:
            outer = compat.widget_cells(self)[0]
        except Exception:  # noqa: BLE001 - 未挂载时按保守宽度排版。
            return 72
        return max(outer - 6, 16)

    def _sync_actions(self) -> None:
        for kind in ("install", "uninstall", "interpreter", "refresh"):
            self.query_one(f"#{kind}", compat.Button).disabled = self._busy

    def _set_status(self, text: str) -> None:
        self._status_rendered = text
        self.last_result = text
        self.query_one("#status", compat.Static).update(compat.plain_text(text))
        self._append_log_line(text, dedupe_last=True)

    def _sync_compact_buttons(self, compact: bool) -> None:
        self.set_class(compact, "compact")
        line_pad = 0 if compact else 1
        for button in self.query("#actions Button"):
            button.styles.line_pad = line_pad

    def on_resize(self, event: compat.events.Resize) -> None:
        self._sync_compact_buttons(event.size.height < 22)
        self._render_all()

    def action_toggle_recorded_only(self) -> None:
        """切换“仅显示清单记录”筛选复选框的键位动作。"""
        checkbox = self.query_one("#recorded-only", compat.Checkbox)
        checkbox.value = not checkbox.value

    @compat.on(compat.Input.Changed, "#package-search")
    def _on_search_changed(self, event: compat.Input.Changed) -> None:
        self._query = event.value
        self._render_packages()

    @compat.on(compat.Checkbox.Changed, "#recorded-only")
    def _on_recorded_only_changed(self, event: compat.Checkbox.Changed) -> None:
        self._recorded_only = bool(event.value)
        self._render_packages()

    @compat.on(compat.ListView.Highlighted)
    def _on_highlighted(self, event: compat.ListView.Highlighted) -> None:
        self._render_fields()

    @compat.on(compat.Button.Pressed)
    def _on_button_pressed(self, event: compat.Button.Pressed) -> None:
        button_id = event.button.id
        if button_id == "interpreter":
            self.request_interpreter()
        elif button_id == "install":
            self.request_install()
        elif button_id == "uninstall":
            self.request_uninstall()
        elif button_id == "refresh":
            self.refresh_state(force=True)

    async def wait_for_idle(self) -> None:
        """等待该页面发起的后台任务结束，供自动化检查与脚本使用。"""
        await compat.wait_for_idle(self.app, lambda: self._busy)
