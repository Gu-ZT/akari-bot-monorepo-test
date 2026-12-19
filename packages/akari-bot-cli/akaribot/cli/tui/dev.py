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
    as_flag,
    as_string_tuple,
    as_text,
    fetch_registry_snapshot,
    invalidate_registry_cache,
    package_list_payload,
    pick,
    tail_text,
)

SOURCE_WORKSPACE = "workspace"
SOURCE_EDITABLE = "editable"
SOURCE_REGISTRY = "registry"
SOURCE_UNKNOWN = "unknown"

# 文案随当前语言解析，常量仅保存文案键。
_SOURCE_KEYS = {
    SOURCE_WORKSPACE: "cli.tui.dev.source_workspace",
    SOURCE_EDITABLE: "cli.tui.dev.source_editable",
    SOURCE_REGISTRY: "cli.tui.dev.source_registry",
    SOURCE_UNKNOWN: "cli.tui.dev.source_unknown",
}
_KIND_KEYS = {
    "module": "cli.tui.dev.kind_module",
    "adapter": "cli.tui.dev.kind_adapter",
    "core": "cli.tui.dev.kind_core",
    "testing": "cli.tui.dev.kind_testing",
}
_MODE_KEYS = {"workspace": "cli.tui.dev.mode_workspace", "installed": "cli.tui.dev.mode_installed"}

EMPTY_CELL = "—"

NAME_MAX_WIDTH = 18
KIND_WIDTH = 8
VERSION_MAX_WIDTH = 10
EDITABLE_WIDTH = 8
SOURCE_MAX_WIDTH = 14
MIN_PATH_WIDTH = 10
COLUMN_GAP = 2
ROW_INDENT = 2

ACTION_TEST = "test"
ACTION_NEW = "new"

TARGET_MODULE = "module"
TARGET_ADAPTER = "adapter"

_DEV_WORKSPACE_ID = "page-dev"
_DEV_DEFAULT_TREE: layout_tree.DockNode = layout_tree.DockSplit(
    "dev-root",
    "y",
    0.85,
    layout_tree.DockSplit(
        "dev-upper",
        "y",
        0.62,
        layout_tree.DockLeaf("packages"),
        layout_tree.DockLeaf("output"),
        fixed_second=9,
    ),
    layout_tree.DockLeaf("detail"),
    fixed_second=3,
)
_DEV_NARROW_TREE: layout_tree.DockNode = layout_tree.DockSplit(
    "dev-root",
    "y",
    0.88,
    layout_tree.DockSplit(
        "dev-upper",
        "y",
        0.60,
        layout_tree.DockLeaf("packages"),
        layout_tree.DockLeaf("output"),
        fixed_second=8,
    ),
    layout_tree.DockLeaf("detail"),
    fixed_second=2,
)

_COLUMN_KEYS: tuple[str, ...] = (
    "cli.tui.dev.col_package",
    "cli.tui.dev.col_kind",
    "cli.tui.dev.col_version",
    "cli.tui.dev.column_editable",
    "cli.tui.dev.col_source",
    "cli.tui.dev.col_path",
)


def _column_titles() -> tuple[str, ...]:
    return tuple(i18n.t(key) for key in _COLUMN_KEYS)


def _canonical_dist(name: str) -> str:
    return name.strip().lower().replace("_", "-").replace(".", "-")


def _action_label(kind: str) -> str:
    return i18n.t("cli.tui.dev.action_label_test" if kind == ACTION_TEST else "cli.tui.dev.action_label_new")


def _name_rejection(name: str) -> str:
    # 页面校验名称中的空白与路径分隔符，其余命名规则由 CLI 校验。
    if not name:
        return i18n.t("cli.tui.dev.new_name_required")
    if any(char.isspace() for char in name) or "/" in name or "\\" in name:
        return i18n.t("cli.tui.dev.new_name_invalid")
    return ""


@dataclass(frozen=True)
class DevPackage:
    """已安装包的来源与可编辑状态。

    :param dist: 分发名，例如 ``akari-bot-module-wiki``。
    :param name: 简称，例如 ``wiki``。
    :param kind: ``module`` / ``adapter`` / ``core`` / ``testing``。
    :param version: 已安装版本。
    :param editable: ``module list --json`` 返回的 editable 标记。
    :param source: ``workspace`` / ``editable`` / ``registry`` / ``unknown``。
    :param path: 本机路径。仅工作区成员有值。
    :param requires_core_api: 声明的 core API 区间。
    :param provides_modules: 该包注册的模块名称。
    :param summary: 包简介。
    """

    dist: str
    name: str = ""
    kind: str = ""
    version: str = ""
    editable: bool = False
    source: str = SOURCE_UNKNOWN
    path: str = ""
    requires_core_api: str = ""
    provides_modules: tuple[str, ...] = ()
    summary: str = ""

    @property
    def display_name(self) -> str:
        """包名列的展示文本。"""
        return self.name or self.dist or i18n.t("cli.tui.dev.unnamed")

    @property
    def kind_label(self) -> str:
        """类型列的展示文本。"""
        key = _KIND_KEYS.get(self.kind)
        return i18n.t(key) if key else self.kind or i18n.t("cli.tui.common.undeclared")

    @property
    def editable_label(self) -> str:
        """editable 列的展示文本。"""
        return i18n.t("cli.tui.dev.yes") if self.editable else i18n.t("cli.tui.dev.no")

    @property
    def source_label(self) -> str:
        """来源列的展示文本。"""
        return i18n.t(_SOURCE_KEYS.get(self.source, _SOURCE_KEYS[SOURCE_UNKNOWN]))

    @property
    def path_text(self) -> str:
        """本机路径列的展示文本。"""
        return self.path or EMPTY_CELL

    @property
    def key(self) -> str:
        """选中项的固定标识。"""
        return self.dist or self.name


@dataclass(frozen=True)
class DevSnapshot:
    """开发环境快照。

    :param instance_root: 实例根目录文本。
    :param meta_path: ``akaribot.toml`` 路径文本。
    :param mode: ``workspace`` / ``installed``。读取失败时为空字符串。
    :param workspace_root: ``[dev] workspace_root`` 原始值。
    :param workspace_exists: 工作区根目录是否为存在的目录。
    :param registry_sources: ``[registry] sources``。
    :param packages: 已安装包记录。
    :param errors: 数据读取错误。
    :param notes: 其他说明，例如工作区未配置。
    """

    instance_root: str = ""
    meta_path: str = ""
    mode: str = ""
    workspace_root: str = ""
    workspace_exists: bool = False
    registry_sources: tuple[str, ...] = ()
    packages: tuple[DevPackage, ...] = ()
    errors: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()

    @property
    def mode_label(self) -> str:
        """模式列的展示文本。"""
        key = _MODE_KEYS.get(self.mode)
        return i18n.t(key) if key else self.mode or i18n.t("cli.tui.dev.mode_unknown")

    @property
    def workspace_label(self) -> str:
        """工作区路径的展示文本。"""
        if not self.workspace_root:
            return i18n.t("cli.tui.dev.workspace_unset")
        key = "cli.tui.dev.workspace_exists" if self.workspace_exists else "cli.tui.dev.workspace_missing"
        return i18n.t(key, path=self.workspace_root)

    def source_counts(self) -> dict[str, int]:
        """按来源统计包数量。"""
        counts: dict[str, int] = {}
        for package in self.packages:
            counts[package.source] = counts.get(package.source, 0) + 1
        return counts


@dataclass(frozen=True)
class ActionResult:
    """操作执行结果。

    :param ok: 子进程退出码是否为 0。
    :param returncode: 子进程退出码。被终止时为信号值。
    :param message: 状态栏显示的单行结论，由数据源按操作与结果生成。
    :param detail: 本次操作的完整输出，供程序化诊断使用。界面按行回显在输出区。
    :param cancelled: 是否由终止请求结束。
    """

    ok: bool = False
    returncode: int = 0
    message: str = ""
    detail: str = ""
    cancelled: bool = False


class StaticDevSource:
    """用于测试的进程内静态数据源。

    :param snapshot: ``load_snapshot`` 的返回值。
    :param action_lines: 操作逐行回放的固定输出。
    :param action_result: 操作返回值。``hold`` 为 ``True`` 时等待 :attr:`gate`。
    :param hold: 设为 ``True`` 时 ``stream_action`` 等待 :attr:`gate`，用于验证运行状态。
    :param workspace_result: ``set_workspace`` 的返回值。
    """

    def __init__(
        self,
        snapshot: DevSnapshot | None = None,
        *,
        action_lines: Sequence[str] = (),
        action_result: ActionResult | None = None,
        hold: bool = False,
        workspace_result: tuple[bool, str] | None = None,
    ) -> None:
        self._snapshot = snapshot or DevSnapshot()
        self._action_lines = tuple(action_lines)
        self._action_result = action_result or ActionResult(ok=True, message="stub action done")
        self._hold = hold
        self._workspace_result = workspace_result or (True, "stub workspace saved")
        self.gate = asyncio.Event()
        self.calls = {"load": 0, "action": 0, "cancel": 0, "workspace": 0}
        self.actions: list[tuple[str, dict[str, Any]]] = []
        self.workspace_calls: list[str] = []
        self.cancelled: list[str] = []
        self._on_line: Callable[[str], None] | None = None

    def load_snapshot(self) -> DevSnapshot:
        """参见 :meth:`DevSource.load_snapshot`。"""
        self.calls["load"] += 1
        return self._snapshot

    async def stream_action(self, kind: str, params: Mapping[str, Any], on_line: Callable[[str], None]) -> ActionResult:
        """参见 :meth:`DevSource.stream_action`。模拟对象在进程内回放固定输出。"""
        self.calls["action"] += 1
        self.actions.append((kind, dict(params)))
        self._on_line = on_line
        try:
            if self._hold:
                await self.gate.wait()
            if kind in self.cancelled:
                return ActionResult(
                    ok=False,
                    returncode=-15,
                    message=i18n.t("cli.tui.dev.action_cancelled", label=_action_label(kind)),
                    cancelled=True,
                )
            for line in self._action_lines:
                on_line(line)
            return self._action_result
        finally:
            self._on_line = None

    def emit(self, line: str) -> bool:
        """向运行中的操作追加一行输出。

        :param line: 输出行。
        :return: 是否送达。无正在运行的操作时返回 ``False``。
        """
        on_line = self._on_line
        if on_line is None:
            return False
        on_line(line)
        return True

    def cancel_action(self, kind: str) -> bool:
        """参见 :meth:`DevSource.cancel_action`。模拟对象记录请求并放行等待中的操作。"""
        self.calls["cancel"] += 1
        self.cancelled.append(kind)
        self.gate.set()
        return True

    def set_workspace(self, path: str) -> tuple[bool, str]:
        """参见 :meth:`DevSource.set_workspace`。模拟对象记录路径并返回固定结果。"""
        self.calls["workspace"] += 1
        self.workspace_calls.append(path)
        return self._workspace_result


@runtime_checkable
class DevSource(Protocol):
    """开发环境状态与操作的数据源接口。"""

    def load_snapshot(self) -> DevSnapshot:
        """返回工作区配置与已安装包清单。读取错误记录在快照中，由调用方按字段展示。"""

    async def stream_action(self, kind: str, params: Mapping[str, Any], on_line: Callable[[str], None]) -> ActionResult:
        """执行 CLI 操作，通过 ``on_line`` 逐行返回输出。

        :param kind: :data:`ACTION_TEST` 或 :data:`ACTION_NEW`。
        :param params: 操作参数，``test`` 使用 ``args``（追加到 ``test`` 之后的参数）与 ``cwd``，
            ``new`` 使用 ``name`` / ``target`` / ``directory`` 与 ``cwd``。
        :param on_line: 每行输出的回调函数。
        :return: 操作结果。
        """

    def cancel_action(self, kind: str) -> bool:
        """请求终止正在执行的操作，返回是否已发送终止请求。"""

    def set_workspace(self, path: str) -> tuple[bool, str]:
        """写入工作区根目录并同步可编辑安装指针。

        :param path: 工作区根目录，空字符串表示从实例目录向上检测。
        :return: 是否成功，以及写入状态栏的文案。
        """


def normalize_packages(payload: Any, members: Mapping[str, str] | None = None) -> tuple[DevPackage, ...]:
    """将包清单输出转换为包记录，优先按工作区成员索引判定来源。

    :param payload: ``json.loads`` 的结果。支持对象与数组。
    :param members: 规范化分发名到本机路径的映射。
    :return: 按类型与分发名排序的包记录。
    """
    index = dict(members or {})
    if isinstance(payload, Mapping):
        raw: Any = None
        for key in ("packages", "items", "installed", "data"):
            candidate = payload.get(key)
            if isinstance(candidate, Sequence) and not isinstance(candidate, (str, bytes)):
                raw = candidate
                break
        entries = list(raw) if raw is not None else []
    elif isinstance(payload, Sequence) and not isinstance(payload, (str, bytes)):
        entries = list(payload)
    else:
        entries = []
    packages: list[DevPackage] = []
    for entry in entries:
        if isinstance(entry, str):
            entry = {"dist": entry}
        if not isinstance(entry, Mapping):
            continue
        dist = as_text(pick(entry, "dist", "dist_name", "distribution", "package"))
        name = as_text(pick(entry, "name", "module", "short_name"))
        editable = as_flag(pick(entry, "editable", default=False))
        # `uv workspace` 安装不一定标记为 editable，来源判定优先采用成员索引。
        path = index.get(_canonical_dist(dist or name), "")
        if path:
            source = SOURCE_WORKSPACE
        elif editable:
            source = SOURCE_EDITABLE
        elif dist or name:
            source = SOURCE_REGISTRY
        else:
            source = SOURCE_UNKNOWN
        packages.append(
            DevPackage(
                dist=dist or name,
                name=name,
                kind=as_text(pick(entry, "kind", "type", "category")),
                version=as_text(pick(entry, "version", "installed_version")),
                editable=editable,
                source=source,
                path=path,
                requires_core_api=as_text(pick(entry, "requires_core_api", "core_api")),
                provides_modules=as_string_tuple(pick(entry, "provides_modules", default=())),
                summary=as_text(pick(entry, "summary", "description")),
            )
        )
    packages.sort(key=lambda item: (item.kind, item.dist))
    return tuple(packages)


class DevSourceError(RuntimeError):
    """数据源不可用（子进程缺失、退出码非零或输出不是 JSON）。"""


class SubprocessDevSource:
    """通过子进程读取包清单，在 CLI 进程内读取本机实例元数据。

    :param root: 实例根目录。默认使用当前实例。
    :param timeout: 子进程的超时秒数。
    :param action_timeout: 单次操作的超时秒数。
    :param runner: 子进程执行函数，签名与 :func:`subprocess.run` 相同，可供测试注入。
    :param meta_reader: 实例元数据读取回调函数，默认读取 ``akaribot.toml``，可供测试注入。
    """

    def __init__(
        self,
        *,
        root: Path | str | None = None,
        timeout: float = 120.0,
        action_timeout: float = 1800.0,
        runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
        meta_reader: Callable[[], Mapping[str, Any]] | None = None,
    ) -> None:
        self.timeout = timeout
        self.action_timeout = action_timeout
        self.calls = {"load": 0}
        self._client = CliClient(root=root, timeout=timeout, runner=runner)
        self._meta_reader = meta_reader
        self._action_process: asyncio.subprocess.Process | None = None
        self._action_cancelled = False

    @property
    def root(self) -> Path:
        """返回实例根目录，依次采用指定路径、当前实例或自动定位结果。"""
        return self._client.root

    def load_snapshot(self) -> DevSnapshot:
        """参见 :meth:`DevSource.load_snapshot`。"""
        self.calls["load"] += 1
        meta, errors = self._read_meta()
        notes: list[str] = []
        workspace_root = as_text(meta.get("workspace_root"))
        members: dict[str, str] = {}
        if workspace_root:
            members, member_errors = self._workspace_members(workspace_root)
            errors.extend(member_errors)
        else:
            notes.append(i18n.t("cli.tui.dev.note_no_workspace"))
        packages: tuple[DevPackage, ...] = ()
        payload, list_error = self._list_packages()
        if list_error:
            errors.append(list_error)
        else:
            packages = normalize_packages(payload, members)
        return DevSnapshot(
            instance_root=as_text(meta.get("instance_root")) or str(self.root),
            meta_path=as_text(meta.get("meta_path")),
            mode=as_text(meta.get("mode")),
            workspace_root=workspace_root,
            workspace_exists=bool(workspace_root) and Path(workspace_root).expanduser().is_dir(),
            registry_sources=as_string_tuple(meta.get("registry_sources")),
            packages=packages,
            errors=tuple(errors),
            notes=tuple(notes),
        )

    async def stream_action(self, kind: str, params: Mapping[str, Any], on_line: Callable[[str], None]) -> ActionResult:
        """异步执行 CLI 操作，逐行返回输出并支持终止请求。"""
        argv = self._action_argv(kind, params)
        self._action_cancelled = False
        try:
            process = await self._client.spawn_async(
                (), cwd=self._action_cwd(params), raw_argv=argv, stderr_to_stdout=True
            )
        except CliClientError as error:
            raise self._translate_error(error, kind) from error
        self._action_process = process
        received: list[str] = []
        try:
            returncode = await asyncio.wait_for(self._pump(process, on_line, received), timeout=self.action_timeout)
        except TimeoutError:
            process.kill()
            await process.wait()
            raise DevSourceError(
                i18n.t("cli.tui.dev.src_timeout", cmd=" ".join(argv), seconds=f"{self.action_timeout:.0f}")
            ) from None
        except asyncio.CancelledError:
            process.kill()
            raise
        finally:
            self._action_process = None
        detail = "\n".join(received)
        if self._action_cancelled:
            return ActionResult(
                ok=False,
                returncode=returncode,
                message=i18n.t("cli.tui.dev.action_cancelled", label=_action_label(kind)),
                detail=detail,
                cancelled=True,
            )
        ok = returncode == 0
        if ok:
            invalidate_registry_cache(self.root)
        suffix = "ok" if ok else "failed"
        return ActionResult(
            ok=ok,
            returncode=returncode,
            message=i18n.t(f"cli.tui.dev.action_{kind}_{suffix}", code=returncode),
            detail=detail,
        )

    def cancel_action(self, kind: str) -> bool:
        """参见 :meth:`DevSource.cancel_action`。向操作子进程发送终止信号。"""
        process = self._action_process
        if process is None or process.returncode is not None:
            return False
        self._action_cancelled = True
        process.terminate()
        return True

    def set_workspace(self, path: str) -> tuple[bool, str]:
        """参见 :meth:`DevSource.set_workspace`。通过 CLI 子命令写入实例设置。"""
        args = ["workspace", "set"]
        value = path.strip()
        if value:
            args.append(value)
        args.append("--json")
        try:
            payload = self._run_json(args, "workspace set --json")
        except DevSourceError as error:
            return False, str(error)
        root = str(payload.get("root") or "") if isinstance(payload, Mapping) else ""
        relinked = payload.get("relinked", 0) if isinstance(payload, Mapping) else 0
        if isinstance(payload, Mapping) and payload.get("changed") is False and not relinked:
            return True, i18n.t("cli.tui.dev.workspace_no_change", root=root)
        return True, i18n.t("cli.tui.dev.workspace_saved", root=root, count=relinked)

    @staticmethod
    async def _pump(process: asyncio.subprocess.Process, on_line: Callable[[str], None], received: list[str]) -> int:
        stream = process.stdout
        if stream is not None:
            async for raw in stream:
                line = raw.decode("utf-8", errors="replace").rstrip()
                if not line:
                    continue
                received.append(line)
                on_line(line)
        return await process.wait()

    def _action_argv(self, kind: str, params: Mapping[str, Any]) -> list[str]:
        if kind == ACTION_NEW:
            # 非交互模式使表单未提供的选项采用默认值，避免子进程等待输入。
            target = as_text(params.get("target")) or TARGET_MODULE
            args = [
                "new",
                target,
                as_text(params.get("name")),
                "--non-interactive",
                # 明确传递开关值，使 CLI 参数与表单状态一致。
                "--config" if as_flag(params.get("config")) else "--no-config",
            ]
            if target != TARGET_ADAPTER:
                # `new adapter` 仅支持 `--config`，跳过模块专用参数。
                args.append("--database" if as_flag(params.get("database")) else "--no-database")
                args.append("--tests" if as_flag(params.get("tests")) else "--no-tests")
            directory = as_text(params.get("directory"))
            if directory:
                args += ["--dir", directory]
            return self.cli_argv(*args)
        return self.cli_argv(ACTION_TEST, *as_string_tuple(params.get("args")))

    def _action_cwd(self, params: Mapping[str, Any]) -> str:
        # 测试路径与新包目录相对工作区根目录解析。未配置工作区时使用实例根目录。
        return as_text(params.get("cwd")) or str(self.root)

    def _read_meta(self) -> tuple[dict[str, Any], list[str]]:
        if self._meta_reader is not None:
            try:
                return dict(self._meta_reader()), []
            except Exception as error:  # noqa: BLE001 - 模拟对象读取失败仅作为错误返回。
                return {}, [i18n.t("cli.tui.dev.meta_read_failed", kind=type(error).__name__, error=error)]
        try:
            from akaribot.cli.instance import InstanceMeta, find_instance_root
        except ImportError as error:
            return {}, [i18n.t("cli.tui.dev.meta_module_missing", error=error)]
        root = find_instance_root(self.root)
        if root is None:
            return {}, [i18n.t("cli.tui.dev.not_instance", root=self.root)]
        try:
            meta = InstanceMeta.load(root)
        except Exception as error:  # noqa: BLE001 - 元数据损坏不应中断页面。
            return {"instance_root": str(root)}, [
                i18n.t("cli.tui.dev.meta_parse_failed", kind=type(error).__name__, error=error)
            ]
        return {
            "instance_root": str(root),
            "meta_path": str(meta.path),
            "mode": meta.mode,
            "workspace_root": meta.workspace_root,
            "registry_sources": meta.registry_sources,
        }, []

    def _workspace_members(self, workspace_root: str) -> tuple[dict[str, str], list[str]]:
        path = Path(workspace_root).expanduser()
        if not path.is_dir():
            return {}, [i18n.t("cli.tui.dev.workspace_dir_missing", path=path)]
        try:
            from akaribot.cli.venv import workspace_index
        except ImportError as error:
            return {}, [i18n.t("cli.tui.dev.venv_module_missing", error=error)]
        try:
            index = workspace_index(path)
        except Exception as error:  # noqa: BLE001 - 工作区扫描失败仅回退来源判定。
            return {}, [i18n.t("cli.tui.dev.scan_failed", kind=type(error).__name__, error=error)]
        return {_canonical_dist(dist): str(member.path) for dist, member in index.items()}, []

    def _list_packages(self) -> tuple[Any, str]:
        if self._client.is_local:
            try:
                snapshot = fetch_registry_snapshot(self.root, timeout=self.timeout)
                if snapshot.error is not None:
                    raise snapshot.error
            except Exception as error:  # noqa: BLE001 - 包清单读取失败仅写入快照错误列表。
                return None, str(error)
            return package_list_payload(snapshot.packages), ""
        try:
            return self._run_json(("module", "list", "--json"), "module list --json"), ""
        except DevSourceError as error:
            return None, str(error)

    def cli_argv(self, *args: str) -> list[str]:
        """构造调用当前 CLI 的 argv，规则参见 :mod:`akaribot.cli.invocation`。"""
        return self._client.argv(*args)

    def _translate_error(self, error: CliClientError, label: str) -> DevSourceError:
        if error.kind == "missing":
            return DevSourceError(i18n.t("cli.tui.dev.src_exe_missing", path=error.argv[0], error=error.cause))
        if error.kind == "timeout":
            return DevSourceError(i18n.t("cli.tui.dev.src_timeout", cmd=error.command, seconds=f"{self.timeout:.0f}"))
        if error.kind == "exit":
            return DevSourceError(
                i18n.t(
                    "cli.tui.dev.src_exit_code",
                    cmd=error.command,
                    code=error.returncode,
                    tail=tail_text(error.stderr),
                )
            )
        if error.kind == "empty":
            return DevSourceError(i18n.t("cli.tui.dev.src_empty_output", label=label))
        if error.kind == "bad_json":
            return DevSourceError(i18n.t("cli.tui.dev.src_bad_json", label=label, error=error.cause))
        return DevSourceError(i18n.t("cli.tui.dev.src_oserror", cmd=error.command, error=error.cause or error))

    def _run_json(self, args: Sequence[str], label: str) -> Any:
        argv = self.cli_argv(*args)
        try:
            return self._client.run_json((), raw_argv=argv)
        except CliClientError as error:
            raise self._translate_error(error, label) from error


@dataclass(frozen=True)
class PackageLayout:
    """包列表列宽，单位为终端列。仅渲染宽度大于 0 的列。

    :param name_width: 包名列。
    :param kind_width: 类型列。
    :param version_width: 版本列。
    :param editable_width: editable 列。
    :param source_width: 来源列。
    :param path_width: 本机路径列。
    """

    name_width: int
    kind_width: int
    version_width: int
    editable_width: int
    source_width: int
    path_width: int

    def widths(self) -> tuple[int, ...]:
        """按列序返回宽度。"""
        return (
            self.name_width,
            self.kind_width,
            self.version_width,
            self.editable_width,
            self.source_width,
            self.path_width,
        )


class NewPackageScreen(compat.Screen):
    """新建包对话框，用于填写名称、类型、目录与生成选项。

    确认时校验名称，有效时返回 ``akaribot new`` 的参数，无效时在对话框内显示提示并保持打开。
    按 Esc 键或点击“关闭”按钮时返回 ``None``。

    :param kind: 初始脚手架类型，``module`` 或 ``adapter``。
    """

    DEFAULT_CSS = """
    NewPackageScreen {
        align: center middle;
    }
    NewPackageScreen #new-box {
        width: 76;
        max-width: 95%;
        height: auto;
        max-height: 95%;
        border: round $primary;
        background: $surface;
        padding: 1 1;
    }
    NewPackageScreen #new-title {
        text-style: bold;
    }
    NewPackageScreen #new-fields, NewPackageScreen #new-dir-row, NewPackageScreen #new-switches {
        height: 3;
    }
    NewPackageScreen #new-name, NewPackageScreen #new-dir {
        width: 1fr;
    }
    NewPackageScreen #new-kind {
        width: auto;
        margin: 0 0 0 1;
    }
    NewPackageScreen #new-config, NewPackageScreen #new-database, NewPackageScreen #new-tests {
        width: auto;
        padding: 1 0 0 1;
    }
    NewPackageScreen #new-hint {
        height: auto;
        padding: 0 1;
        color: $text-muted;
    }
    NewPackageScreen #new-buttons {
        height: auto;
    }
    """

    def __init__(self, kind: str = TARGET_MODULE) -> None:
        super().__init__()
        self.kind = kind
        self.hint_text = i18n.t("cli.tui.dev.new_skeleton_hint")

    def compose(self) -> compat.ComposeResult:
        """初始化名称、类型、目录、开关、提示与按钮。"""
        with compat.Vertical(id="new-box"):
            yield compat.Static(compat.plain_text(i18n.t("cli.tui.dev.new_title")), id="new-title", markup=False)
            with compat.Horizontal(id="new-fields"):
                yield compat.Input(placeholder=i18n.t("cli.tui.dev.new_name_placeholder"), id="new-name")
                yield compat.Button(self._kind_label(), id="new-kind")
            with compat.Horizontal(id="new-dir-row"):
                yield compat.Input(placeholder=i18n.t("cli.tui.dev.new_dir_placeholder"), id="new-dir")
            with compat.Horizontal(id="new-switches"):
                yield compat.Checkbox(i18n.t("cli.tui.dev.new_config"), id="new-config")
                yield compat.Checkbox(i18n.t("cli.tui.dev.new_database"), id="new-database")
                yield compat.Checkbox(i18n.t("cli.tui.dev.new_tests"), value=True, id="new-tests")
            yield compat.Static(compat.plain_text(self.hint_text, style="dim"), id="new-hint", markup=False)
            yield compat.ButtonFlow(
                ("new-confirm", i18n.t("cli.tui.dev.new_confirm"), "primary"),
                ("new-close", i18n.t("cli.tui.dev.new_close")),
                id="new-buttons",
            )

    def on_mount(self) -> None:
        """同步类型相关选项并聚焦名称输入框。"""
        self._sync_kind()
        compat.focus_now(self.query_one("#new-name", compat.Input))

    def _kind_label(self) -> str:
        label_key = "cli.tui.dev.new_kind_adapter" if self.kind == TARGET_ADAPTER else "cli.tui.dev.new_kind_module"
        return i18n.t("cli.tui.dev.new_kind_toggle", kind=i18n.t(label_key))

    def _sync_kind(self) -> None:
        self.query_one("#new-kind", compat.Button).label = self._kind_label()
        # 适配器脚手架不支持 database 与 tests 选项。
        adapter = self.kind == TARGET_ADAPTER
        for selector in ("#new-database", "#new-tests"):
            self.query_one(selector, compat.Checkbox).disabled = adapter

    def _toggle_kind(self) -> None:
        self.kind = TARGET_ADAPTER if self.kind == TARGET_MODULE else TARGET_MODULE
        self._sync_kind()

    def on_button_pressed(self, event: compat.Button.Pressed) -> None:
        """切换类型、提交或关闭。"""
        if event.button.id == "new-kind":
            self._toggle_kind()
        elif event.button.id == "new-confirm":
            self.submit()
        elif event.button.id == "new-close":
            self.dismiss(None)

    def on_input_submitted(self, event: compat.Input.Submitted) -> None:
        """在任一输入框中按 Enter 键时提交表单。"""
        self.submit()

    def key_ctrl_k(self) -> None:
        """按 Ctrl+K 切换包类型。"""
        self._toggle_kind()

    def key_escape(self) -> None:
        """按 Esc 键关闭对话框并放弃当前输入。"""
        self.dismiss(None)

    def submit(self) -> None:
        """校验名称。有效时关闭对话框并返回参数。"""
        name = str(self.query_one("#new-name", compat.Input).value).strip()
        rejection = _name_rejection(name)
        if rejection:
            self.hint_text = rejection
            self.query_one("#new-hint", compat.Static).update(compat.plain_text(rejection, style="bold red"))
            compat.focus_now(self.query_one("#new-name", compat.Input))
            return
        self.dismiss(
            {
                "name": name,
                "target": self.kind,
                "directory": str(self.query_one("#new-dir", compat.Input).value).strip(),
                "config": bool(self.query_one("#new-config", compat.Checkbox).value),
                "database": bool(self.query_one("#new-database", compat.Checkbox).value),
                "tests": bool(self.query_one("#new-tests", compat.Checkbox).value),
            }
        )


class DevPage(compat.StatusLogMixin, compat.Vertical):
    """开发页面，提供包清单、测试与脚手架操作。

    :param source: 数据源，默认为 :class:`SubprocessDevSource`。
    :param cache_ttl: 缓存有效期（秒）。超期后调用 :meth:`refresh_snapshot` 时重新读取数据。
    """

    can_focus = True

    BINDINGS = compat.bindings(
        ("r", "refresh", i18n.t("cli.tui.dev.action_refresh")),
        ("t", "run_tests", i18n.t("cli.tui.dev.action_run_tests")),
        ("n", "new_package", i18n.t("cli.tui.dev.action_new_package")),
        ("w", "set_workspace", i18n.t("cli.tui.dev.action_set_workspace")),
        ("o", "focus_output", i18n.t("cli.tui.dev.action_focus_output")),
        ("l", "toggle_log", i18n.t("cli.tui.common.bind_toggle_log"), False),
        ("escape", "cancel_action", i18n.t("cli.tui.dev.action_cancel"), False),
    )

    DEFAULT_CSS = """
    DevPage {
        layout: vertical;
        height: 1fr;
    }
    DevPage #dev-body {
        height: 1fr;
    }
    DevPage #workspace {
        height: 4;
        padding: 0 1;
        color: $text-muted;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    DevPage #columns {
        height: 1;
        padding: 0 1;
        color: $text-muted;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    DevPage #package-list {
        height: 1fr;
        border: round $primary;
    }
    DevPage #package-list > ListItem {
        padding: 0;
    }
    DevPage #package-list Static {
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    DevPage #actions {
        height: auto;
        padding: 0 0 0 1;
    }
    DevPage #test-path-row {
        height: 3;
        padding: 0 0 0 1;
    }
    DevPage #test-path-label {
        width: auto;
        padding: 1 1 0 0;
        color: $text-muted;
    }
    DevPage #test-path {
        width: 1fr;
    }
    DevPage #action-panel {
        width: 1fr;
        height: 1fr;
    }
    DevPage #action-output-title {
        height: 1;
        padding: 0 1;
        color: $text-muted;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    DevPage #action-output {
        width: 1fr;
        height: 1fr;
        border: round $primary;
        padding: 0 1;
    }
    DevPage #action-output-text {
        width: 1fr;
    }
    DevPage #detail {
        width: 1fr;
        height: 1fr;
        padding: 0 1;
        color: $text-muted;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    """ + compat.status_log_css("DevPage")

    def __init__(
        self,
        source: DevSource | None = None,
        *,
        cache_ttl: float = 30.0,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self._activated = False
        self.source: DevSource = source if source is not None else SubprocessDevSource()
        self.cache_ttl = cache_ttl
        self.last_error: str = ""
        self.last_result: str = ""
        self._snapshot = DevSnapshot()
        self._loaded_at: float = 0.0
        self._selected_key: str | None = None
        self._busy: bool = False
        self._row_texts: tuple[str, ...] = ()
        self._package_rows: tuple[tuple[str, ...], ...] = ()
        self._header_text: str = ""
        self._status_rendered: str = i18n.t("cli.tui.common.status_ready")
        self._workspace_rendered: str = ""
        self._detail_rendered: str = ""
        self._action_kind: str = ""
        self._action_lines: list[str] = []
        self._action_rendered: str = ""
        self._output_title_rendered: str = ""
        self._output_revealed: bool = False
        self._output_pane_visible: bool | None = None
        self._action_result: ActionResult | None = None
        self._cancel_requested: bool = False
        self._new_kind: str = TARGET_MODULE
        self._init_status_log()

    def compose(self) -> compat.ComposeResult:
        initial_tree = compat.load_page_layout(self, _DEV_WORKSPACE_ID, _DEV_DEFAULT_TREE)
        with compat.DockWorkspace(
            _DEV_WORKSPACE_ID,
            _DEV_DEFAULT_TREE,
            initial_tree=initial_tree,
            compact_min_width=70,
            compact_min_height=16,
            compact_hide_splitters=True,
            narrow_tree=_DEV_NARROW_TREE,
            narrow_width=70,
            on_layout_changed=self._on_layout_changed,
            id="dev-body",
        ):
            with compat.DockPane(
                "packages",
                i18n.t("cli.tui.dock.pane_dev_packages"),
                min_width=24,
                min_height=6,
                id="pane-dev-packages",
            ):
                yield compat.Static(i18n.t("cli.tui.dev.workspace_pending"), id="workspace", markup=False)
                yield compat.Static("", id="columns", markup=False)
                yield compat.ListView(id="package-list")
            pane_output = compat.DockPane(
                "output",
                i18n.t("cli.tui.dock.pane_dev_output"),
                min_width=24,
                min_height=5,
                id="pane-dev-output",
            )
            pane_output.display = False
            with pane_output:
                with compat.Vertical(id="action-panel"):
                    yield compat.Static("", id="action-output-title", markup=False)
                    with compat.VerticalScroll(id="action-output"):
                        yield compat.Static(i18n.t("cli.tui.dev.output_empty"), id="action-output-text", markup=False)
            with compat.DockPane(
                "detail",
                i18n.t("cli.tui.dock.pane_dev_detail"),
                min_width=24,
                min_height=2,
                id="pane-dev-detail",
            ):
                yield compat.Static(i18n.t("cli.tui.dev.detail_placeholder"), id="detail", markup=False)
        with compat.Horizontal(id="test-path-row"):
            yield compat.Static(i18n.t("cli.tui.dev.test_path_label"), id="test-path-label", markup=False)
            yield compat.Input(placeholder=i18n.t("cli.tui.dev.test_path_placeholder"), id="test-path")
        yield compat.ButtonFlow(
            ("run-tests", compat.key_hint(i18n.t("cli.tui.dev.action_run_tests"), "t"), "primary"),
            ("new-package", compat.key_hint(i18n.t("cli.tui.dev.action_new_package"), "n")),
            ("set-workspace", compat.key_hint(i18n.t("cli.tui.dev.action_set_workspace"), "w")),
            ("focus-output", compat.key_hint(i18n.t("cli.tui.dev.action_focus_output"), "o")),
            ("refresh", compat.key_hint(i18n.t("cli.tui.dev.action_refresh"), "r")),
            id="actions",
        )
        yield from self.compose_status_log(i18n.t("cli.tui.common.status_ready"))

    def _on_layout_changed(self, tree: layout_tree.DockNode) -> None:
        compat.save_page_layout(self, _DEV_WORKSPACE_ID, tree, _DEV_DEFAULT_TREE)
        if (self._snapshot.packages or self._loaded_at) and compat.mounted(self):
            self.call_after_refresh(self._render_all)

    def _dock_workspace(self) -> compat.DockWorkspace | None:
        widget = self._action_widget("#dev-body")
        return widget if isinstance(widget, compat.DockWorkspace) else None

    def on_mount(self) -> None:
        compat.set_text_selection(self, False)
        self._mount_status_log()
        self._render_action_panel()

    def activate(self) -> None:
        """首次显示时读取工作区快照。"""
        if self._activated:
            return
        self._activated = True
        self.refresh_snapshot()

    @property
    def snapshot(self) -> DevSnapshot:
        """仅返回缓存快照。"""
        return self._snapshot

    @property
    def packages(self) -> tuple[DevPackage, ...]:
        """返回缓存中的包记录。"""
        return self._snapshot.packages

    @property
    def selected_package(self) -> DevPackage | None:
        """返回列表当前高亮项对应的包。"""
        packages = self._snapshot.packages
        if not packages:
            return None
        # 后台请求可能在页面卸载后完成，访问控件前需要检查挂载状态。
        if not compat.mounted(self):
            return None
        list_view = self.query_one("#package-list", compat.ListView)
        index = compat.highlighted_index(list_view)
        if index is None or index >= len(packages):
            return None
        return packages[index]

    @property
    def workspace_text(self) -> str:
        """返回顶部工作区面板当前文本。"""
        return self._workspace_rendered

    @property
    def header_text(self) -> str:
        """返回列标题行当前文本。"""
        return self._header_text

    @property
    def status_text(self) -> str:
        """返回状态栏当前文本。"""
        return self._status_rendered

    @property
    def detail_text(self) -> str:
        """返回详情栏当前文本。"""
        return self._detail_rendered

    def row_texts(self) -> tuple[str, ...]:
        """返回最近一次渲染结果中的包行文本。"""
        return self._row_texts

    def package_cells(self) -> tuple[tuple[str, ...], ...]:
        """返回最近一次渲染结果中的包行各列取值，顺序与列表一致。"""
        return self._package_rows

    def cache_age(self) -> float:
        """返回缓存自上次读取以来的秒数。从未读取时为无穷大。"""
        if not self._loaded_at:
            return float("inf")
        return time.monotonic() - self._loaded_at

    @property
    def action_kind(self) -> str:
        return self._action_kind

    @property
    def action_result(self) -> ActionResult | None:
        return self._action_result

    @property
    def action_output_text(self) -> str:
        return self._action_rendered

    @property
    def output_title_text(self) -> str:
        """返回输出区标题行当前文本，包含行数与跟随状态。"""
        return self._output_title_rendered

    @property
    def new_form_open(self) -> bool:
        """返回新建包对话框是否打开。"""
        return isinstance(self.app.screen, NewPackageScreen)

    @property
    def new_hint_text(self) -> str:
        """返回新建包对话框的提示。对话框未打开时为空字符串。"""
        screen = self.app.screen
        return screen.hint_text if isinstance(screen, NewPackageScreen) else ""

    def action_lines(self) -> tuple[str, ...]:
        return tuple(self._action_lines)

    def test_args(self) -> tuple[str, ...]:
        """按空白拆分并返回测试输入框中的参数。"""
        return self._split_args(self._input_text("#test-path"))

    def refresh_snapshot(self, *, force: bool = False) -> None:
        """读取工作区配置与包清单。

        :param force: 为 ``True`` 时忽略缓存，否则在缓存有效期内仅重绘缓存内容。
        """
        if not force and self._loaded_at and self.cache_age() < self.cache_ttl:
            self._render_all()
            self._set_status(
                i18n.t(
                    "cli.tui.dev.status_cached",
                    age=f"{self.cache_age():.1f}",
                    total=len(self._snapshot.packages),
                )
            )
            return
        self._set_status(i18n.t("cli.tui.dev.status_loading"))
        self.run_worker(self._load(), group="dev-load", exclusive=True)

    async def _load(self) -> bool:
        try:
            snapshot = await asyncio.to_thread(self.source.load_snapshot)
        except Exception as error:  # noqa: BLE001 - 数据源异常不应中断界面。
            self._snapshot = DevSnapshot()
            self._loaded_at = time.monotonic()
            self.last_error = f"{type(error).__name__}: {error}"
            self._render_all()
            self._set_status(i18n.t("cli.tui.dev.status_load_failed", error=self.last_error))
            return False
        self._snapshot = snapshot
        self._loaded_at = time.monotonic()
        self.last_error = i18n.t("cli.tui.common.error_separator").join(snapshot.errors)
        self.last_result = self._result_line(len(snapshot.packages))
        self._render_all()
        if snapshot.errors:
            self._set_status(i18n.t("cli.tui.common.error_separator").join((self.last_result, self.last_error)))
        else:
            self._set_status(self.last_result)
        return True

    def _result_line(self, count: int) -> str:
        counts = self._snapshot.source_counts()
        detail = i18n.t("cli.tui.dev.status_separator").join(
            i18n.t("cli.tui.dev.source_count", label=i18n.t(_SOURCE_KEYS[key]), count=counts[key])
            for key in (SOURCE_WORKSPACE, SOURCE_EDITABLE, SOURCE_REGISTRY)
            if counts.get(key)
        )
        if not detail:
            return i18n.t("cli.tui.dev.status_loaded", total=count)
        return i18n.t("cli.tui.dev.status_loaded_detail", total=count, detail=detail)

    def invalidate_cache(self) -> None:
        """清除缓存有效期，使下次请求重新读取数据。"""
        self._loaded_at = 0.0
        self._snapshot = DevSnapshot()

    def run_tests(self, args: Sequence[str] | None = None) -> None:
        """运行 ``akaribot test``。已有操作在运行时拒绝重复启动。

        :param args: 追加到 ``test`` 之后的参数。默认使用输入框内容，为空时无附加参数。
        """
        if not self._action_ready():
            return
        tokens = tuple(args) if args is not None else self.test_args()
        self._start_action(ACTION_TEST, {"args": tokens, "cwd": self._snapshot.workspace_root})

    def open_new_form(self) -> None:
        """打开新建包对话框。有操作正在运行时拒绝打开并更新状态栏。"""
        if self._action_kind:
            self._set_status(i18n.t("cli.tui.dev.status_action_busy", label=_action_label(self._action_kind)))
            return
        compat.push_screen(self.app, NewPackageScreen(self._new_kind), self._on_new_package)

    def _on_new_package(self, payload: dict[str, Any] | None) -> None:
        if payload is None:
            self.focus_primary()
            return
        # 记录上次选择的类型，下次打开对话框时沿用。
        self._new_kind = str(payload["target"])
        if not self._action_ready():
            return
        self._start_action(ACTION_NEW, {**payload, "cwd": self._snapshot.workspace_root})
        self.focus_primary()

    def open_workspace_form(self) -> None:
        """打开工作区设置对话框。预先填充当前工作区根目录，为空表示自动检测。"""
        if self._action_kind:
            self._set_status(i18n.t("cli.tui.dev.status_action_busy", label=_action_label(self._action_kind)))
            return
        compat.ask_text(
            self.app,
            title=i18n.t("cli.tui.dev.workspace_title"),
            confirm_label=i18n.t("cli.tui.dev.workspace_confirm"),
            cancel_label=i18n.t("cli.tui.dev.workspace_cancel"),
            hint=i18n.t("cli.tui.dev.workspace_hint"),
            placeholder=i18n.t("cli.tui.dev.workspace_placeholder"),
            initial=self._snapshot.workspace_root,
            callback=self._on_workspace_path,
        )

    def _on_workspace_path(self, value: str | None) -> None:
        if value is None:
            self.focus_primary()
            return
        self.run_worker(self._apply_workspace(value.strip()), group="dev-action", exclusive=True)

    async def _apply_workspace(self, path: str) -> None:
        source = getattr(self.source, "set_workspace", None)
        if not callable(source):
            self._set_status(i18n.t("cli.tui.dev.status_action_unsupported"))
            return
        self._set_status(i18n.t("cli.tui.dev.status_workspace_running"))
        try:
            written, message = await asyncio.to_thread(source, path)
        except Exception as error:  # noqa: BLE001 - 数据源异常不应中断界面。
            self._set_status(i18n.t("cli.tui.dev.workspace_failed", detail=f"{type(error).__name__}: {error}"))
            return
        if not written:
            self._set_status(i18n.t("cli.tui.dev.workspace_failed", detail=message))
            return
        # 工作区变化会影响包来源判定，重新读取清单后再显示写入结果。
        self.invalidate_cache()
        await self._load()
        self._set_status(message)

    def cancel_running_action(self) -> None:
        """请求终止运行中的操作。仅在存在运行中的操作时通知数据源终止。"""
        if not self._action_kind:
            return
        if self._cancel_requested:
            return
        cancel = getattr(self.source, "cancel_action", None)
        if not callable(cancel):
            self._set_status(i18n.t("cli.tui.dev.status_cancel_unsupported"))
            return
        if not cancel(self._action_kind):
            self._set_status(i18n.t("cli.tui.dev.status_cancel_none"))
            return
        self._cancel_requested = True
        self._set_status(i18n.t("cli.tui.dev.status_cancel_requested", label=_action_label(self._action_kind)))

    def _action_ready(self) -> bool:
        if self._action_kind:
            self._set_status(i18n.t("cli.tui.dev.status_action_busy", label=_action_label(self._action_kind)))
            return False
        if not callable(getattr(self.source, "stream_action", None)):
            self._set_status(i18n.t("cli.tui.dev.status_action_unsupported"))
            return False
        return True

    def _start_action(self, kind: str, params: Mapping[str, Any]) -> None:
        self._action_kind = kind
        self._action_lines = []
        self._action_result = None
        self._cancel_requested = False
        self._render_action_panel()
        self._set_status(self._running_text())
        self.run_worker(self._run_action(kind, dict(params)), group="dev-action", exclusive=True)

    async def _run_action(self, kind: str, params: Mapping[str, Any]) -> None:
        try:
            result = await self.source.stream_action(kind, params, self._on_action_line)
        except Exception as error:  # noqa: BLE001 - 数据源异常不应中断界面。
            result = ActionResult(
                message=i18n.t("cli.tui.dev.status_action_error", error=f"{type(error).__name__}: {error}")
            )
        status = self._conclusion_text(kind, result)
        if result.ok and kind == ACTION_NEW:
            # 创建包后刷新清单，并保留本次操作的状态结果。
            self.invalidate_cache()
            await self._load()
        self._action_kind = ""
        self._action_result = result
        self._set_status(status)
        self._render_action_panel()

    def _on_action_line(self, line: str) -> None:
        # 追加输出后布局尚未更新，需要使用追加前的视口判断是否继续滚动跟随。
        follow = self._output_at_end()
        self._action_lines.append(line)
        self._append_log_line(line)
        self._render_action_output(pin=follow)
        if self._action_kind:
            self._set_status(self._running_text())

    def _running_text(self) -> str:
        key = (
            "cli.tui.dev.status_test_running" if self._action_kind == ACTION_TEST else "cli.tui.dev.status_new_running"
        )
        return i18n.t(key, count=len(self._action_lines))

    def _conclusion_text(self, kind: str, result: ActionResult) -> str:
        if result.message:
            conclusion = result.message
        elif result.cancelled:
            conclusion = i18n.t("cli.tui.dev.action_cancelled", label=_action_label(kind))
        else:
            key = "cli.tui.dev.status_action_done" if result.ok else "cli.tui.dev.status_action_failed"
            conclusion = i18n.t(key, code=result.returncode)
        return i18n.t("cli.tui.dev.status_separator").join((conclusion, i18n.t("cli.tui.dev.status_next_step")))

    def _input_text(self, selector: str) -> str:
        try:
            return str(self.query_one(selector, compat.Input).value).strip()
        except Exception:  # noqa: BLE001 - 控件缺失时按空输入处理。
            return ""

    @staticmethod
    def _split_args(text: str) -> tuple[str, ...]:
        return tuple(text.split())

    def _render_all(self) -> None:
        if not compat.mounted(self):
            return
        list_view = self.query_one("#package-list", compat.ListView)
        inner_width = self._list_inner_width(list_view)
        layout = self._build_layout(inner_width)
        self._header_text = self._compose_row(_column_titles(), layout)
        self.query_one("#columns", compat.Static).update(compat.plain_text(self._header_text))
        cells = [self._row_cells(package) for package in self._snapshot.packages]
        self._package_rows = tuple(cells)
        self._row_texts = tuple(self._compose_row(row, layout) for row in cells)
        compat.rebuild_rows(list_view, self._row_texts, self._index_for_key())
        self._sync_workspace()
        self._sync_detail()
        self._sync_actions()

    def _list_inner_width(self, list_view: compat.ListView) -> int:
        try:
            outer = compat.widget_cells(list_view)[0]
        except Exception:  # noqa: BLE001 - 未挂载时按保守宽度排版。
            return 76
        return max(outer - 4, 8)

    def _build_layout(self, inner_width: int) -> PackageLayout:
        packages = self._snapshot.packages
        titles = _column_titles()
        name_width = min(
            max(compat.column_width([package.display_name for package in packages] + [titles[0]]), 10),
            NAME_MAX_WIDTH,
        )
        version_width = min(
            max(compat.column_width([package.version or "-" for package in packages] + [titles[2]]), 6),
            VERSION_MAX_WIDTH,
        )
        kind_width = max(KIND_WIDTH, compat.display_width(titles[1]))
        editable_width = max(EDITABLE_WIDTH, compat.display_width(titles[3]))
        source_width = min(
            max(compat.column_width([package.source_label for package in packages] + [titles[4]]), 6),
            SOURCE_MAX_WIDTH,
        )
        for keep_source, keep_path in ((True, True), (True, False), (False, False)):
            widths = [name_width, kind_width, version_width, editable_width]
            if keep_source:
                widths.append(source_width)
            remaining = inner_width - ROW_INDENT - sum(widths) - COLUMN_GAP * len(widths)
            if keep_path and remaining >= MIN_PATH_WIDTH:
                return PackageLayout(name_width, kind_width, version_width, editable_width, source_width, remaining)
            if not keep_path and remaining >= 0:
                return PackageLayout(
                    name_width,
                    kind_width,
                    version_width,
                    editable_width,
                    source_width if keep_source else 0,
                    0,
                )
        budget = max(inner_width - ROW_INDENT - kind_width - editable_width - COLUMN_GAP * 3, 8)
        version_width = min(version_width, 4)
        name_width = max(budget - version_width, 4)
        return PackageLayout(name_width, kind_width, version_width, editable_width, 0, 0)

    def _row_cells(self, package: DevPackage) -> tuple[str, ...]:
        return (
            package.display_name,
            package.kind_label,
            package.version or EMPTY_CELL,
            package.editable_label,
            package.source_label,
            package.path_text,
        )

    def _compose_row(self, cells: Sequence[str], layout: PackageLayout) -> str:
        parts = [compat.fit_cells(value, width) for value, width in zip(cells, layout.widths()) if width > 0]
        return (" " * ROW_INDENT + (" " * COLUMN_GAP).join(parts)).rstrip()

    def _index_for_key(self) -> int:
        if self._selected_key is not None:
            for index, package in enumerate(self._snapshot.packages):
                if package.key == self._selected_key:
                    return index
        return 0

    def _sync_workspace(self) -> None:
        snapshot = self._snapshot
        sources = i18n.t("cli.tui.common.list_separator").join(snapshot.registry_sources) or i18n.t(
            "cli.tui.dev.sources_unset"
        )
        lines = [
            i18n.t(
                "cli.tui.dev.instance_line",
                root=snapshot.instance_root or i18n.t("cli.tui.common.unknown"),
                mode=snapshot.mode_label,
            ),
            i18n.t("cli.tui.dev.workspace_line", workspace=snapshot.workspace_label),
            i18n.t("cli.tui.dev.sources_line", sources=sources),
        ]
        notes = [*snapshot.notes, *snapshot.errors]
        summary = (
            i18n.t("cli.tui.common.error_separator").join(notes)
            if notes
            else i18n.t("cli.tui.dev.packages_installed", total=len(snapshot.packages))
        )
        lines.append(i18n.t("cli.tui.dev.notes_line", notes=summary))
        text = "\n".join(self._fit_page_width(line) for line in lines)
        self._workspace_rendered = text
        self.query_one("#workspace", compat.Static).update(compat.plain_text(text))

    def _fit_page_width(self, text: str) -> str:
        try:
            width = compat.widget_cells(self)[0] - 2
        except Exception:  # noqa: BLE001 - 未挂载时按保守宽度排版。
            width = 78
        return compat.truncate_cells(text, max(width, 8))

    def _sync_detail(self) -> None:
        package = self.selected_package
        if package is None:
            key = "cli.tui.dev.detail_hint_select" if self._snapshot.packages else "cli.tui.dev.detail_empty"
            text = i18n.t(key)
            self._detail_rendered = text
            self.query_one("#detail", compat.Static).update(compat.plain_text(text))
            return
        self._selected_key = package.key
        first = i18n.t(
            "cli.tui.dev.detail_first",
            dist=package.dist,
            source=package.source_label,
            path=package.path or i18n.t("cli.tui.dev.path_outside_workspace"),
        )
        provides = i18n.t("cli.tui.common.list_separator").join(package.provides_modules) or i18n.t(
            "cli.tui.common.none"
        )
        second = i18n.t(
            "cli.tui.dev.detail_second",
            version=package.version or i18n.t("cli.tui.common.unknown"),
            editable=package.editable_label,
            core_api=package.requires_core_api or i18n.t("cli.tui.common.undeclared"),
            provides=provides,
        )
        text = f"{self._fit_page_width(first)}\n{self._fit_page_width(second)}"
        self._detail_rendered = text
        self.query_one("#detail", compat.Static).update(compat.plain_text(text))

    def _sync_actions(self) -> None:
        running = bool(self._action_kind)
        self.query_one("#refresh", compat.Button).disabled = self._busy
        self.query_one("#run-tests", compat.Button).disabled = running
        self.query_one("#new-package", compat.Button).disabled = running

    def _render_action_panel(self) -> None:
        visible = bool(self._action_kind or self._action_lines or self._output_revealed)
        workspace = self._dock_workspace()
        if workspace is not None and self._output_pane_visible is not visible:
            self._output_pane_visible = visible
            workspace.set_pane_visible("output", visible)
        for selector in ("#action-output-title", "#action-output"):
            widget = self._action_widget(selector)
            if widget is not None:
                widget.display = visible
        self._render_action_output()
        self._sync_actions()

    def _render_action_output(self, *, pin: bool = False) -> None:
        self._action_rendered = "\n".join(self._action_lines)
        output = self._action_widget("#action-output-text")
        if output is not None:
            text = self._action_rendered or i18n.t("cli.tui.dev.output_empty")
            output.update(compat.plain_text(text))
        self._sync_output_title()
        if pin:
            self._pin_output_to_end()

    def _sync_output_title(self) -> None:
        parts = [i18n.t("cli.tui.dev.output_title", count=len(self._action_lines))]
        if self._action_kind and not self._output_at_end():
            parts.append(i18n.t("cli.tui.dev.output_paused"))
        text = self._fit_page_width(i18n.t("cli.tui.dev.status_separator").join(parts))
        self._output_title_rendered = text
        title = self._action_widget("#action-output-title")
        if title is not None:
            title.update(compat.plain_text(text))

    def _output_pane(self) -> compat.VerticalScroll | None:
        widget = self._action_widget("#action-output")
        return widget if isinstance(widget, compat.VerticalScroll) else None

    def _output_at_end(self) -> bool:
        pane = self._output_pane()
        if pane is None:
            return True
        return bool(pane.is_vertical_scroll_end)

    def _scroll_output_end(self) -> None:
        pane = self._output_pane()
        if pane is None:
            return
        scroll_end = getattr(pane, "scroll_end", None)
        if not callable(scroll_end):
            return
        try:
            scroll_end(animate=False)
        except TypeError:
            scroll_end()

    def _pin_output_to_end(self) -> None:
        self._scroll_output_end()
        # 布局更新后重新滚动到底部，避免将过期的滚动范围误判定为主动操作。
        if self.is_mounted:
            self.call_after_refresh(self._scroll_output_end)

    def _action_widget(self, selector: str) -> compat.Widget | None:
        # 后台请求可能在页面卸载后完成，访问控件前需要检查挂载状态。
        if not compat.mounted(self):
            return None
        return self.query_one(selector)

    def _set_status(self, text: str) -> None:
        self.last_result = text
        self._status_rendered = text
        self.query_one("#status", compat.Static).update(compat.plain_text(self._fit_page_width(text)))
        self._append_log_line(text, dedupe_last=True)

    def on_resize(self, event: compat.events.Resize) -> None:
        if self._snapshot.packages or self._loaded_at:
            self._render_all()

    @compat.on(compat.ListView.Highlighted)
    def _on_highlighted(self, event: compat.ListView.Highlighted) -> None:
        self._sync_detail()

    @compat.on(compat.Button.Pressed)
    def _on_button_pressed(self, event: compat.Button.Pressed) -> None:
        button_id = event.button.id
        if button_id == "refresh":
            self.refresh_snapshot(force=True)
        elif button_id == "run-tests":
            self.run_tests()
        elif button_id == "new-package":
            self.open_new_form()
        elif button_id == "set-workspace":
            self.open_workspace_form()
        elif button_id == "focus-output":
            self.focus_output()

    @compat.on(compat.Input.Submitted, "#test-path")
    def _on_test_path_submitted(self, event: compat.Input.Submitted) -> None:
        self.run_tests()

    def focus_primary(self) -> None:
        """聚焦包列表。列表为空时聚焦页面容器。"""
        compat.focus_first(self, "#package-list")

    def action_refresh(self) -> None:
        invalidate_registry_cache()
        self.refresh_snapshot(force=True)

    def action_run_tests(self) -> None:
        self.run_tests()

    def action_new_package(self) -> None:
        self.open_new_form()

    def action_set_workspace(self) -> None:
        self.open_workspace_form()

    def action_focus_output(self) -> None:
        self.focus_output()

    def focus_output(self) -> None:
        """显示并聚焦输出区。无输出时显示提示。"""
        self._output_revealed = True
        self._render_action_panel()
        pane = self._output_pane()
        if pane is not None:
            compat.focus_now(pane)

    def action_cancel_action(self) -> None:
        if self._action_kind:
            self.cancel_running_action()

    async def wait_for_idle(self) -> None:
        """等待该页面发起的后台任务结束，供自动化检查与脚本使用。"""
        await compat.wait_for_idle(self.app, lambda: bool(self._action_kind))
