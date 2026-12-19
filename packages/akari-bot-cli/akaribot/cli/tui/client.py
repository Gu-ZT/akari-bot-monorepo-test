"""TUI 统一的 CLI 子进程客户端与公共数据规范化工具。

集中管理子进程构造、实例根目录解析、JSON 输出提取、尾部截断与标准操作结果封装，
供各页面 ``Subprocess*Source`` 共用。
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import subprocess
import threading
import time
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from akaribot.cli import i18n, invocation
from akaribot.cli.tui import context

DEFAULT_TAIL_LIMIT = 400
DEFAULT_QUERY_TIMEOUT = 120.0
# 同一实例的 registry 缓存有效秒数，供短时间内连续的概览、诊断与模块查询共享结果。
DEFAULT_REGISTRY_CACHE_TTL = 5.0


@dataclass(frozen=True)
class OperationResult:
    """一次子进程操作的结果。

    :param ok: 子进程是否成功退出。
    :param message: 一行结论，用于状态栏与通知。
    :param detail: 补充输出，通常为标准输出或标准错误的尾部。
    """

    ok: bool
    message: str
    detail: str = ""


class CliClientError(RuntimeError):
    """CLI 子进程执行或 JSON 解析失败。

    :param kind: 失败分类，可选 ``missing``、``timeout``、``oserror``、``exit``、``empty``、``bad_json``
        或 ``bad_payload``。
    :param argv: 实际执行的命令参数。
    :param message: 可直接展示的错误文本。
    :param returncode: 子进程退出码，未启动或超时时为 ``None``。
    :param stdout: 子进程标准输出。
    :param stderr: 子进程标准错误。
    :param timeout: 触发超时时的秒数上限。
    :param cause: 底层异常对象。
    """

    def __init__(
        self,
        kind: str,
        argv: Sequence[str],
        message: str,
        *,
        returncode: int | None = None,
        stdout: str = "",
        stderr: str = "",
        timeout: float | None = None,
        cause: Exception | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.argv = tuple(str(item) for item in argv)
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.timeout = timeout
        self.cause = cause

    @property
    def command(self) -> str:
        """返回以空格拼接的命令文本。"""
        return " ".join(self.argv)


def tail_text(text: str | None, limit: int = DEFAULT_TAIL_LIMIT) -> str:
    """去除首尾空白并保留文本尾部指定字符数。

    :param text: 原始输出文本。
    :param limit: 保留的最大字符数。
    :return: 截断后的文本。
    """
    return (text or "").strip()[-limit:]


def signal_name(number: int) -> str:
    """将信号编号转换为信号名称，未知编号返回其字符串形式。

    :param number: 正整数信号编号。
    :return: 信号名称文本。
    """
    try:
        return signal.Signals(number).name
    except ValueError:
        return str(number)


def extract_json(stdout: str | None) -> Any:
    """从子进程标准输出提取 JSON 对象或数组。

    优先解析完整输出。当输出包含多行且首部夹带日志时，回退解析最后一行 JSON。

    :param stdout: 子进程标准输出文本。
    :return: 解析后的 JSON 值。
    :raises ValueError: 输出为空或不是有效的 JSON。
    """
    text = (stdout or "").strip()
    if not text:
        raise ValueError("empty")
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if len(lines) > 1 and lines[-1].startswith(("{", "[")):
            try:
                return json.loads(lines[-1])
            except json.JSONDecodeError:
                pass
        raise error


def pick(source: Any, *names: str, default: Any = None) -> Any:
    """按候选字段名称依次从映射或对象读取首个非空值。

    :param source: 映射或任意对象。
    :param names: 按优先级排列的字段名称。
    :param default: 全部缺失时返回的默认值。
    :return: 首个匹配的非空值，否则返回默认值。
    """
    for name in names:
        if isinstance(source, Mapping) and source.get(name) is not None:
            return source[name]
        value = getattr(source, name, None)
        if value is not None:
            return value
    return default


def as_text(value: Any, *, separator: str | None = None) -> str:
    """将任意值规范化为去空白文本，序列按分隔符拼接。

    :param value: 原始字段值。
    :param separator: 序列元素的拼接分隔符，默认采用公共列表分隔符。
    :return: 规范化后的字符串。
    """
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (list, tuple, set)):
        joiner = i18n.t("cli.tui.common.list_separator") if separator is None else separator
        return joiner.join(item for item in (as_text(entry, separator=joiner) for entry in value) if item)
    return str(value).strip()


def as_string_tuple(value: Any) -> tuple[str, ...]:
    """将字符串或序列规范化为非空字符串元组。

    :param value: 原始字段值。
    :return: 过滤空项后的字符串元组。
    """
    if isinstance(value, str):
        stripped = value.strip()
        return (stripped,) if stripped else ()
    if isinstance(value, (list, tuple, set)):
        return tuple(text for entry in value if (text := as_text(entry)))
    if isinstance(value, Sequence) and not isinstance(value, bytes):
        return tuple(text for entry in value if (text := as_text(entry)))
    return ()


def as_flag(value: Any) -> bool:
    """将布尔值、布尔字符串或常规对象转换为布尔值。

    :param value: 原始字段值。
    :return: 布尔结果。
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().casefold() in {"1", "true", "yes", "on"}
    return bool(value)


def use_local_cli(*, runner: Any | None = None) -> bool:
    """判断当前是否可以直接在进程内调用 CLI 服务函数。

    :param runner: 自定义同步子进程执行器，传入时使用外部子进程路径。
    :return: 未注入自定义执行器且未设置 ``AKARIBOT_CLI_BIN`` 时返回 ``True``。
    """
    return runner is None and not os.environ.get("AKARIBOT_CLI_BIN", "").strip()


class CliClient:
    """统一的 CLI 子进程调用客户端。

    每次调用均按统一优先级动态解析实例根目录并注入 ``AKARI_INSTANCE_DIR``，供各页面数据源复用。

    :param root: 明确指定的实例根目录，为 ``None`` 时按界面当前实例与自动定位解析。
    :param timeout: 默认子进程超时秒数。
    :param runner: 同步子进程执行函数，签名与 :func:`subprocess.run` 相同，测试可注入。
    """

    def __init__(
        self,
        *,
        root: Path | str | None = None,
        timeout: float = DEFAULT_QUERY_TIMEOUT,
        runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
    ) -> None:
        self._root_override = Path(root).expanduser().resolve() if root is not None else None
        self.timeout = timeout
        self._custom_runner = runner is not None
        self._runner = runner or subprocess.run

    @property
    def is_local(self) -> bool:
        """返回该客户端是否可直接调用进程内 CLI 逻辑。"""
        return use_local_cli(runner=self._runner if self._custom_runner else None)

    @property
    def root(self) -> Path:
        """返回实例根目录，依次采用明确指定、界面当前实例、自动定位与当前目录。"""
        return context.resolve_root(self._root_override)

    def root_optional(self, *, start: Path | str | None = None) -> Path | None:
        """返回实例根目录，未定位到任何实例时返回 ``None``。

        :param start: 自动向上查找时的起点目录。
        :return: 实例根目录绝对路径或 ``None``。
        """
        return context.resolve_root_optional(self._root_override, start=start)

    def argv(self, *args: str) -> list[str]:
        """构造调用当前 CLI 的命令参数列表。

        :param args: 传递给 CLI 的子命令与选项。
        :return: 完整命令参数列表。
        """
        return invocation.cli_argv(*args)

    def env(self, root: Path | None = None) -> dict[str, str]:
        """构造附带 ``AKARI_INSTANCE_DIR`` 的子进程环境变量字典。

        :param root: 目标实例根目录，省略时使用 :attr:`root`。
        :return: 环境变量字典副本。
        """
        return invocation.cli_env(self.root if root is None else root)

    def run(
        self,
        args: Sequence[str],
        *,
        timeout: float | None = None,
        cwd: Path | None = None,
        root: Path | None = None,
        raw_argv: Sequence[str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """同步执行一次 CLI 子进程并返回原始结果。

        :param args: 子命令与选项，未传入 ``raw_argv`` 时通过 :meth:`argv` 组装。
        :param timeout: 本次调用超时秒数，省略时使用默认超时。
        :param cwd: 子进程工作目录，省略时使用目标实例根目录。
        :param root: 写入环境变量的实例根目录，省略时使用 :attr:`root`。
        :param raw_argv: 完整命令参数列表，设置后直接传入子进程，跳过入口拼接。
        :return: 子进程完成对象。
        :raises CliClientError: 可执行文件缺失、执行超时或系统调用失败。
        """
        argv = list(raw_argv) if raw_argv is not None else self.argv(*args)
        target_root = self.root if root is None else root
        work_dir = target_root if cwd is None else cwd
        limit = self.timeout if timeout is None else timeout
        try:
            return self._runner(
                argv,
                cwd=str(work_dir),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=limit,
                env=self.env(target_root),
            )
        except FileNotFoundError as error:
            raise CliClientError("missing", argv, f"{argv[0]}: {error}", cause=error) from error
        except subprocess.TimeoutExpired as error:
            raise CliClientError(
                "timeout",
                argv,
                i18n.t("cli.tui.client.timeout", command=" ".join(argv), seconds=f"{limit:g}"),
                timeout=limit,
                cause=error,
            ) from error
        except OSError as error:
            raise CliClientError("oserror", argv, f"{' '.join(argv)}: {error}", cause=error) from error

    def run_json(
        self,
        args: Sequence[str],
        *,
        timeout: float | None = None,
        cwd: Path | None = None,
        root: Path | None = None,
        raw_argv: Sequence[str] | None = None,
        allow_nonzero: bool = False,
        expect_mapping: bool = False,
    ) -> Any:
        """同步执行一次 CLI 子进程并解析其标准输出中的 JSON。

        :param args: 子命令与选项。
        :param timeout: 本次调用超时秒数。
        :param cwd: 子进程工作目录。
        :param root: 目标实例根目录。
        :param raw_argv: 完整命令参数列表，设置后直接使用。
        :param allow_nonzero: 是否在退出码非零时仍尝试解析标准输出中的 JSON。
        :param expect_mapping: 是否要求解析结果为 JSON 对象。
        :return: 解析后的 JSON 值。
        :raises CliClientError: 子进程执行失败、退出码非零、输出为空或 JSON 格式不符。
        """
        completed = self.run(args, timeout=timeout, cwd=cwd, root=root, raw_argv=raw_argv)
        argv = list(raw_argv) if raw_argv is not None else self.argv(*args)
        stdout = completed.stdout or ""
        stderr = completed.stderr or ""
        if not allow_nonzero and completed.returncode != 0:
            raise CliClientError(
                "exit",
                argv,
                tail_text(stderr) or tail_text(stdout) or i18n.t("cli.tui.client.exit_code", code=completed.returncode),
                returncode=completed.returncode,
                stdout=stdout,
                stderr=stderr,
            )
        try:
            payload = extract_json(stdout)
        except json.JSONDecodeError as error:
            raise CliClientError(
                "bad_json",
                argv,
                str(error),
                returncode=completed.returncode,
                stdout=stdout,
                stderr=stderr,
                cause=error,
            ) from error
        except ValueError:
            raise CliClientError(
                "empty",
                argv,
                i18n.t("cli.common.no_output"),
                returncode=completed.returncode,
                stdout=stdout,
                stderr=stderr,
            ) from None
        if expect_mapping and not isinstance(payload, Mapping):
            raise CliClientError(
                "bad_payload",
                argv,
                i18n.t("cli.common.json_not_object"),
                returncode=completed.returncode,
                stdout=stdout,
                stderr=stderr,
            )
        return payload

    def run_operation(
        self,
        args: Sequence[str],
        *,
        label: str,
        timeout: float | None = None,
        cwd: Path | None = None,
        root: Path | None = None,
        raw_argv: Sequence[str] | None = None,
        tail_limit: int = DEFAULT_TAIL_LIMIT,
        timeout_message: str | None = None,
        report_signal: bool = False,
        signal_message: Callable[[str], str] | None = None,
    ) -> OperationResult:
        """运行写入类 CLI 子命令并封装为标准 :class:`OperationResult`。

        :param args: 子命令与选项。
        :param label: 展示在结果文案中的操作名称。
        :param timeout: 本次调用超时秒数。
        :param cwd: 子进程工作目录。
        :param root: 目标实例根目录。
        :param raw_argv: 完整命令参数列表，设置后直接使用。
        :param tail_limit: 详情尾部的最大字符数。
        :param timeout_message: 超时时的自定义结论文本。
        :param report_signal: 是否将负退出码映射为信号提示。
        :param signal_message: 负退出码时的自定义结论生成函数。
        :return: 标准操作结果。
        """
        limit = self.timeout if timeout is None else timeout
        try:
            completed = self.run(args, timeout=limit, cwd=cwd, root=root, raw_argv=raw_argv)
        except CliClientError as error:
            if error.kind == "timeout":
                message = timeout_message or i18n.t("cli.tui.common.failed_label", label=label)
                return OperationResult(False, message, "")
            cause = error.cause
            detail = f"{type(cause).__name__}: {cause}" if cause is not None else str(error)
            return OperationResult(False, i18n.t("cli.tui.common.failed_label", label=label), detail)
        if completed.returncode == 0:
            detail = tail_text(completed.stdout, tail_limit) or tail_text(completed.stderr, tail_limit)
            return OperationResult(True, i18n.t("cli.tui.common.op_ok", label=label), detail)
        detail = tail_text(completed.stderr, tail_limit) or tail_text(completed.stdout, tail_limit)
        if report_signal and completed.returncode < 0:
            sig = signal_name(-completed.returncode)
            message = (
                signal_message(sig)
                if signal_message is not None
                else i18n.t("cli.tui.common.op_failed", label=label, code=completed.returncode)
            )
            return OperationResult(False, message, detail)
        return OperationResult(
            False,
            i18n.t("cli.tui.common.op_failed", label=label, code=completed.returncode),
            detail,
        )

    async def spawn_async(
        self,
        args: Sequence[str],
        *,
        cwd: Path | str | None = None,
        root: Path | None = None,
        raw_argv: Sequence[str] | None = None,
        stderr_to_stdout: bool = False,
    ) -> asyncio.subprocess.Process:
        """异步启动 CLI 子进程供流式读取或常驻服务使用。

        :param args: 子命令与选项。
        :param cwd: 子进程工作目录，省略时使用目标实例根目录。
        :param root: 目标实例根目录。
        :param raw_argv: 完整命令参数列表，设置后直接使用。
        :param stderr_to_stdout: 是否将标准错误合并至标准输出。
        :return: 异步子进程对象。
        :raises CliClientError: 可执行文件缺失或启动失败。
        """
        argv = list(raw_argv) if raw_argv is not None else self.argv(*args)
        target_root = self.root if root is None else root
        work_dir = str(target_root if cwd is None else cwd)
        stderr_target = asyncio.subprocess.STDOUT if stderr_to_stdout else asyncio.subprocess.PIPE
        try:
            return await asyncio.create_subprocess_exec(
                *argv,
                cwd=work_dir,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=stderr_target,
                env=self.env(target_root),
            )
        except FileNotFoundError as error:
            raise CliClientError("missing", argv, f"{argv[0]}: {error}", cause=error) from error
        except OSError as error:
            raise CliClientError("oserror", argv, f"{' '.join(argv)}: {error}", cause=error) from error


@dataclass(frozen=True)
class RegistrySnapshot:
    """单次 core ``registry --json`` 查询的共享解析结果。

    :param payload: ``registry --json`` 解析后的原始 JSON 值。
    :param packages: 规范化分发名到包信息对象的映射。
    :param adapters: 供适配器与诊断逻辑使用的已安装适配器清单。
    :param available: ``registry --json`` 是否成功返回有效数据。
    :param note: 失败原因或条目解析补充说明。
    :param error: 查询失败时的异常对象，成功时为 ``None``。
    """

    payload: Any
    packages: Mapping[str, Any]
    adapters: Any
    available: bool
    note: str = ""
    error: Exception | None = None


_REGISTRY_META_LOCK = threading.Lock()
_REGISTRY_LOCKS: dict[Path, threading.Lock] = {}
_REGISTRY_CACHE: dict[Path, tuple[float, RegistrySnapshot]] = {}


def _registry_lock_for(root: Path) -> threading.Lock:
    with _REGISTRY_META_LOCK:
        lock = _REGISTRY_LOCKS.get(root)
        if lock is None:
            lock = threading.Lock()
            _REGISTRY_LOCKS[root] = lock
        return lock


def invalidate_registry_cache(root: Path | str | None = None) -> None:
    """清除指定实例或全部实例的共享 ``registry`` 缓存。

    :param root: 目标实例根目录，为 ``None`` 时清除全部缓存项。
    """
    with _REGISTRY_META_LOCK:
        if root is None:
            _REGISTRY_CACHE.clear()
            return
        resolved = Path(root).expanduser().resolve()
        _REGISTRY_CACHE.pop(resolved, None)


def _find_root_upward(start: Path) -> Path | None:
    current = start if start.is_dir() else start.parent
    for candidate in (current, *current.parents):
        if (candidate / "akaribot.toml").is_file():
            return candidate
    return None


def _instance_mod() -> Any:
    from akaribot.cli import instance

    return instance


def _adapter_store_mod() -> Any:
    from akaribot.cli import adapter_store

    return adapter_store


def open_local_instance(root: Path | str) -> Any:
    """按目标路径向上定位并构造本机 :class:`Instance`，忽略进程级环境覆盖。

    :param root: 实例根目录或其子目录。
    :return: 构造完成的 :class:`Instance` 实例。
    :raises InstanceNotFound: 目标路径及其父目录均缺少 ``akaribot.toml``。
    """
    instance_mod = _instance_mod()
    target = Path(root).expanduser().resolve()
    found = _find_root_upward(target)
    if found is None:
        raise instance_mod.InstanceNotFound(
            i18n.t(
                "cli.instance.meta_missing",
                path=target / instance_mod.INSTANCE_META_FILENAME,
                hint=instance_mod.no_instance_hint(),
            )
        )
    return instance_mod.Instance(found)


def run_local_core(
    root: Path | str,
    entrypoint: str,
    *args: str,
    timeout: float = DEFAULT_QUERY_TIMEOUT,
) -> tuple[list[str], subprocess.CompletedProcess[str]]:
    """直接以实例解释器调用 core 入口并捕获输出，省略中间 CLI 进程。

    :param root: 实例根目录或其子目录。
    :param entrypoint: core 入口名称，例如 ``config``、``modules`` 或 ``data``。
    :param args: 传递给 core 入口的命令行参数。
    :param timeout: 子进程超时秒数。
    :return: 包含实际命令参数与子进程完成对象的二元组。
    :raises CliClientError: 实例定位失败、解释器缺失、执行超时或系统调用失败。
    """
    instance_mod = _instance_mod()
    try:
        target = open_local_instance(root)
    except instance_mod.CliError as error:
        argv = ["akaribot", entrypoint, *args]
        raise CliClientError("exit", argv, str(error), returncode=1, stderr=str(error), cause=error) from error
    argv = target.core_argv(entrypoint, *args)
    if not target.python_exists:
        missing = FileNotFoundError(str(target.python))
        raise CliClientError("missing", argv, f"{argv[0]}: {missing}", cause=missing) from missing
    try:
        completed = subprocess.run(  # noqa: S603
            argv,
            cwd=str(target.root),
            env=target.core_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as error:
        raise CliClientError("missing", argv, f"{argv[0]}: {error}", cause=error) from error
    except subprocess.TimeoutExpired as error:
        raise CliClientError(
            "timeout",
            argv,
            i18n.t("cli.tui.client.timeout", command=" ".join(argv), seconds=f"{timeout:g}"),
            timeout=timeout,
            cause=error,
        ) from error
    except OSError as error:
        raise CliClientError("oserror", argv, f"{' '.join(argv)}: {error}", cause=error) from error
    return argv, completed


def run_local_core_json(
    root: Path | str,
    entrypoint: str,
    *args: str,
    timeout: float = DEFAULT_QUERY_TIMEOUT,
    allow_nonzero: bool = False,
    expect_mapping: bool = False,
) -> Any:
    """直接调用 core 入口并解析标准输出中的 JSON。

    :param root: 实例根目录或其子目录。
    :param entrypoint: core 入口名称。
    :param args: 传递给 core 入口的参数。
    :param timeout: 子进程超时秒数。
    :param allow_nonzero: 是否在退出码非零时仍尝试解析标准输出。
    :param expect_mapping: 是否要求解析结果为 JSON 对象。
    :return: 解析后的 JSON 值。
    :raises CliClientError: 子进程执行失败、退出码非零、输出为空或 JSON 格式不符。
    """
    argv, completed = run_local_core(root, entrypoint, *args, timeout=timeout)
    stdout = completed.stdout or ""
    stderr = completed.stderr or ""
    if not allow_nonzero and completed.returncode != 0:
        raise CliClientError(
            "exit",
            argv,
            tail_text(stderr) or tail_text(stdout) or i18n.t("cli.tui.client.exit_code", code=completed.returncode),
            returncode=completed.returncode,
            stdout=stdout,
            stderr=stderr,
        )
    try:
        payload = extract_json(stdout)
    except json.JSONDecodeError as error:
        raise CliClientError(
            "bad_json",
            argv,
            str(error),
            returncode=completed.returncode,
            stdout=stdout,
            stderr=stderr,
            cause=error,
        ) from error
    except ValueError:
        raise CliClientError(
            "empty",
            argv,
            i18n.t("cli.common.no_output"),
            returncode=completed.returncode,
            stdout=stdout,
            stderr=stderr,
        ) from None
    if expect_mapping and not isinstance(payload, Mapping):
        raise CliClientError(
            "bad_payload",
            argv,
            i18n.t("cli.common.json_not_object"),
            returncode=completed.returncode,
            stdout=stdout,
            stderr=stderr,
        )
    return payload


def _canonical_dist(name: str) -> str:
    return name.strip().lower().replace("_", "-").replace(".", "-")


def _iter_registry_package_items(payload: Any) -> list[Mapping[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, Mapping)]
    if not isinstance(payload, Mapping):
        return []
    items: list[Mapping[str, Any]] = []
    for key in ("packages", "entries", "installed", "items"):
        value = payload.get(key)
        if isinstance(value, Mapping):
            for name, entry in value.items():
                if isinstance(entry, Mapping):
                    items.append({"name": name, **entry})
        elif isinstance(value, list):
            items.extend(entry for entry in value if isinstance(entry, Mapping))
    for key, kind in (("modules", "module"), ("adapters", "adapter")):
        value = payload.get(key)
        if isinstance(value, Mapping):
            for name, entry in value.items():
                if isinstance(entry, Mapping):
                    items.append({"kind": kind, "name": name, **entry})
        elif isinstance(value, list):
            for entry in value:
                if isinstance(entry, Mapping):
                    items.append({"kind": kind, **entry})
    if not items and "dist" in payload:
        items.append(payload)
    return items


def _packages_from_registry_payload(payload: Any) -> dict[str, Any]:
    instance_mod = _instance_mod()
    packages: dict[str, Any] = {}
    for item in _iter_registry_package_items(payload):
        info = instance_mod.PackageInfo.from_mapping(item)
        if info.dist:
            packages[_canonical_dist(info.dist)] = info
    return packages


def _iter_adapter_entries(payload: Any) -> list[tuple[Mapping[str, Any], str]]:
    if isinstance(payload, Mapping):
        for key in ("packages", "adapters", "installed", "entries", "items", "registry"):
            value = payload.get(key)
            if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
                hint = key[:-1] if key.endswith("s") else key
                return [(item, hint) for item in value if isinstance(item, Mapping)]
        loose = [(value, "") for value in payload.values() if isinstance(value, Mapping)]
        if loose and all("name" in entry or "dist" in entry or "dist_name" in entry for entry, _ in loose):
            return loose
        return []
    if isinstance(payload, Sequence) and not isinstance(payload, (str, bytes)):
        return [(item, "") for item in payload if isinstance(item, Mapping)]
    return []


def _adapters_from_registry_payload(payload: Any) -> Any:
    store = _adapter_store_mod()
    adapters: dict[str, Any] = {}
    undetermined = 0
    for entry, hint in _iter_adapter_entries(payload):
        manifest = entry.get("manifest")
        manifest = manifest if isinstance(manifest, Mapping) else {}
        name = str(entry.get("name") or entry.get("stem") or "").strip()
        kind = str(entry.get("kind") or hint or "").strip().lower()
        import_path = str(entry.get("import_path") or "").strip()
        if (
            not name
            or kind in store.MODULE_KINDS
            or (kind not in store.ADAPTER_KINDS and ".adapters." not in import_path)
        ):
            if kind not in store.MODULE_KINDS:
                undetermined += 1
            continue
        adapters[name] = store.InstalledAdapter(
            name=name,
            dist=str(entry.get("dist") or entry.get("dist_name") or ""),
            version=str(entry.get("version") or ""),
            import_path=import_path,
            config_table=str(entry.get("config_table") or manifest.get("config_table") or ""),
            platform_name=str(entry.get("platform_name") or manifest.get("platform_name") or ""),
            credential_fields=as_string_tuple(entry.get("credential_fields") or manifest.get("credential_fields")),
            listen_fields=as_string_tuple(entry.get("listen_fields") or manifest.get("listen_fields")),
        )
    note = i18n.t("cli.adapter.registry_undetermined", count=undetermined) if undetermined else ""
    return store.AdapterRegistry(adapters=adapters, available=True, note=note)


def fetch_registry_snapshot(
    root: Path | str,
    *,
    timeout: float = 60.0,
    force: bool = False,
    ttl: float = DEFAULT_REGISTRY_CACHE_TTL,
) -> RegistrySnapshot:
    """查询或复用同一实例的 core ``registry --json`` 快照。

    同一实例上的并发读取通过实例级锁合并为单次 core 子进程调用，并在有效期内供概览、诊断、模块与适配器共享。

    :param root: 实例根目录或其子目录。
    :param timeout: 子进程超时秒数。
    :param force: 设为 ``True`` 时忽略有效缓存并重新查询。
    :param ttl: 缓存有效秒数。
    :return: 包含包清单与适配器清单的共享快照。
    """
    store = _adapter_store_mod()
    instance_mod = _instance_mod()
    target = open_local_instance(root)
    cache_key = target.root
    lock = _registry_lock_for(cache_key)
    with lock:
        if not force:
            cached = _REGISTRY_CACHE.get(cache_key)
            if cached is not None and (time.monotonic() - cached[0]) <= ttl and cached[1].available:
                return cached[1]
        try:
            proc = target.run_core_capture("registry", "--json", timeout=timeout)
        except instance_mod.CliError as error:
            return RegistrySnapshot(
                payload=None,
                packages={},
                adapters=store.AdapterRegistry(note=str(error)),
                available=False,
                note=str(error),
                error=error,
            )
        if proc.returncode != 0:
            err = instance_mod.CoreInvocationError(
                instance_mod.explain_process_failure(proc, i18n.t("cli.instance.what_read_packages")),
                returncode=proc.returncode,
                stderr=proc.stderr or "",
            )
            return RegistrySnapshot(
                payload=None,
                packages={},
                adapters=store.AdapterRegistry(note=str(err)),
                available=False,
                note=str(err),
                error=err,
            )
        try:
            payload = instance_mod.extract_json(proc.stdout or "")
        except instance_mod.CoreInvocationError as error:
            return RegistrySnapshot(
                payload=None,
                packages={},
                adapters=store.AdapterRegistry(note=str(error)),
                available=False,
                note=str(error),
                error=error,
            )
        packages = _packages_from_registry_payload(payload)
        adapters = _adapters_from_registry_payload(payload)
        snapshot = RegistrySnapshot(
            payload=payload,
            packages=packages,
            adapters=adapters,
            available=True,
            note=adapters.note,
            error=None,
        )
        _REGISTRY_CACHE[cache_key] = (time.monotonic(), snapshot)
        return snapshot


def package_list_payload(packages: Mapping[str, Any], *, kind: str | None = None) -> list[dict[str, Any]]:
    """将已安装包映射格式化为与 ``module list --json`` 一致的字典列表。

    :param packages: 分发名到包信息对象的映射。
    :param kind: 可选包类别过滤（``module`` 或 ``adapter``）。
    :return: 按类别与分发名排序的字典列表。
    """
    selected = [info for info in packages.values() if kind is None or info.kind == kind]
    selected.sort(key=lambda info: (info.kind, info.dist))
    return [
        {
            "dist": info.dist,
            "name": info.name,
            "kind": info.kind,
            "version": info.version,
            "editable": info.editable,
            "requires_core_api": info.requires_core_api,
            "summary": info.summary,
            "developers": list(info.developers),
            "provides_modules": list(info.provides_modules),
            "owned_tables": list(info.owned_tables),
            "config_table": info.config_table,
            "dependencies": [f"{dep.dist}{dep.specifier}" if dep.specifier else dep.dist for dep in info.dependencies],
        }
        for info in selected
    ]


def _relative_workspace_path(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def _catalog_summary_text(entry: Any) -> str:
    preferred = i18n.current_locale()
    if text := entry.summary.get(preferred):
        return text
    return next((text for text in entry.summary.values() if text), "")


def local_available_payload(
    root: Path | str,
    *,
    kind: str | None = None,
    search: str | None = None,
    timeout: float = 60.0,
) -> list[dict[str, Any]]:
    """在进程内生成与 ``module available --json`` 一致的可安装包清单。

    :param root: 实例根目录或其子目录。
    :param kind: 可选包类别过滤（``module`` 或 ``adapter``）。
    :param search: 可选关键字过滤。
    :param timeout: 查询已安装包清单时的超时秒数。
    :return: 按类别与分发名排序的可安装包字典列表。
    :raises CliError: 实例定位失败、软件源不可用或已安装包读取失败。
    """
    from akaribot.cli import venv as engine

    target = open_local_instance(root)
    workspace_root = Path(target.meta.workspace_root) if target.meta.workspace_root else None
    workspace_mode = workspace_root is not None and (workspace_root / "packages").is_dir()
    candidates: list[dict[str, Any]] = []
    if workspace_mode and workspace_root is not None:
        index = engine.workspace_index(workspace_root)
        for package in index.values():
            if engine.canonical(package.dist) == engine.CORE_DIST:
                continue
            if package.adapter_names:
                item_kind, names = "adapter", package.adapter_names
            elif package.module_names:
                item_kind, names = "module", package.module_names
            else:
                continue
            detail = _relative_workspace_path(package.path, workspace_root)
            candidates.append(
                {
                    "kind": item_kind,
                    "name": names[0],
                    "dist": package.dist,
                    "version": package.version,
                    "detail": detail,
                    "provides": list(package.provides_modules or package.module_names),
                    "developers": list(engine.package_authors(package.path)),
                }
            )
    else:
        catalog = engine.RegistryCatalog.load(target.meta.registry_sources, offline=False)
        for entry in catalog.entries.values():
            if entry.kind == "core":
                continue
            candidates.append(
                {
                    "kind": entry.kind,
                    "name": entry.name,
                    "dist": entry.dist,
                    "version": entry.latest,
                    "detail": _catalog_summary_text(entry),
                    "provides": list(entry.provides_modules),
                    "developers": list(entry.developers),
                }
            )
    snapshot = fetch_registry_snapshot(target.root, timeout=timeout)
    if snapshot.error is not None:
        raise snapshot.error
    installed = {engine.canonical(info.dist) for info in snapshot.packages.values()}
    needle = (search or "").strip().casefold()
    selected: list[dict[str, Any]] = []
    for item in candidates:
        if kind is not None and item["kind"] != kind:
            continue
        if needle:
            haystack = " ".join((item["name"], item["dist"], item["detail"], *item["provides"])).casefold()
            if needle not in haystack:
                continue
        selected.append(item)
    selected.sort(key=lambda item: (item["kind"], item["dist"]))
    return [
        {
            "dist": item["dist"],
            "name": item["name"],
            "kind": item["kind"],
            "version": item["version"],
            "installed": engine.canonical(item["dist"]) in installed,
            "provides_modules": item["provides"],
            "developers": item["developers"],
            "summary": "" if workspace_mode else item["detail"],
            "origin": item["detail"] if workspace_mode else "",
        }
        for item in selected
    ]


def _doctor_instance_label(config: Any, registry: Any) -> str:
    store = _adapter_store_mod()
    client_name, inferred = store.client_name_for(config, registry)
    suffix = i18n.t("cli.doctor.conflict.inferred_suffix") if inferred else ""
    return i18n.t("cli.doctor.conflict.instance_label", table=config.table, client_name=client_name, suffix=suffix)


def _local_doctor_conflicts(scan: Any, registry: Any) -> list[dict[str, Any]]:
    store = _adapter_store_mod()
    conflicts: list[dict[str, Any]] = []
    observations: list[tuple[Any, Any]] = []
    for config in scan.instances:
        adapter = registry.adapters.get(config.platform)
        declared = adapter.listen_fields if adapter else ()
        for endpoint in store.listen_endpoints(config.values, declared):
            if endpoint.local and endpoint.port:
                observations.append((endpoint, config))
    for index, (endpoint, config) in enumerate(observations):
        for other_endpoint, other in observations[index + 1 :]:
            if config.table == other.table or endpoint.port != other_endpoint.port:
                continue
            if not store.hosts_overlap(endpoint.host, other_endpoint.host):
                continue
            both_enabled = config.enabled and other.enabled
            first = _doctor_instance_label(config, registry)
            second = _doctor_instance_label(other, registry)
            conflicts.append(
                {
                    "kind": "port",
                    "level": "error" if both_enabled else "warning",
                    "platform": config.platform if config.platform == other.platform else "",
                    "instances": [config.table, other.table],
                    "message": i18n.t(
                        "cli.doctor.conflict.port",
                        address=endpoint.display(),
                        other_address=other_endpoint.display(),
                        first=first,
                        second=second,
                        note="" if both_enabled else i18n.t("cli.doctor.conflict.not_all_enabled"),
                    ),
                    "detail": {
                        "address": endpoint.display(),
                        "other_address": other_endpoint.display(),
                        "port": endpoint.port,
                    },
                }
            )

    groups: dict[tuple[str, str, str], list[Any]] = defaultdict(list)
    for config in scan.instances:
        adapter = registry.adapters.get(config.platform)
        if not registry.available:
            fields: Sequence[str] = tuple(config.secrets)
        elif adapter is None:
            fields = ()
        else:
            fields = adapter.credential_fields
        for name in fields:
            if name == "enable":
                continue
            value = config.secrets.get(name, config.values.get(name))
            if value is None or store.is_placeholder(value):
                continue
            if isinstance(value, str):
                if not value.strip():
                    continue
            elif isinstance(value, (list, tuple, dict, set)) and not value:
                continue
            normalized = json.dumps(value, sort_keys=True, default=str)
            groups[(config.platform, name, normalized)].append(config)
    for (platform, name, normalized), members in sorted(groups.items()):
        if len(members) < 2:
            continue
        all_enabled = all(member.enabled for member in members)
        labels = i18n.t("cli.common.list_separator").join(
            _doctor_instance_label(member, registry) for member in members
        )
        tables = [member.table for member in members]
        conflicts.append(
            {
                "kind": "credential",
                "level": "error" if all_enabled else "warning",
                "platform": platform,
                "instances": tables,
                "message": i18n.t(
                    "cli.doctor.conflict.credential",
                    labels=labels,
                    field=name,
                    length=len(normalized),
                    note="" if all_enabled else i18n.t("cli.doctor.conflict.not_all_enabled"),
                ),
                "detail": {"field": name, "length": len(normalized), "tables": tables},
            }
        )

    if registry.available:
        for config in scan.instances:
            if config.platform in registry.adapters:
                continue
            conflicts.append(
                {
                    "kind": "orphan",
                    "level": "warning",
                    "platform": config.platform,
                    "instances": [config.table],
                    "message": i18n.t(
                        "cli.doctor.conflict.orphan",
                        path=config.path,
                        table=config.table,
                        platform=config.platform,
                    ),
                    "detail": {"config_file": str(config.path), "table": config.table},
                }
            )

    conflicts.sort(key=lambda item: (item["kind"], tuple(item["instances"])))
    conflicts.extend(
        {
            "kind": "config",
            "level": "error",
            "platform": "",
            "instances": [],
            "message": i18n.t("cli.doctor.conflict.config", error=error),
            "detail": {"error": error},
        }
        for error in scan.errors
    )
    return conflicts


def local_doctor_payload(root: Path | str, *, timeout: float = 60.0) -> dict[str, Any]:
    """在进程内诊断配置冲突并返回与 ``doctor --json`` 一致的字典结构。

    :param root: 实例根目录或其子目录。
    :param timeout: 查询已安装适配器清单时的超时秒数。
    :return: 诊断结果映射。
    :raises CliError: 实例目录缺失或不可读取。
    """
    store = _adapter_store_mod()
    target = open_local_instance(root)
    scan = store.scan_adapter_instances(target)
    registry = fetch_registry_snapshot(target.root, timeout=timeout).adapters
    conflicts = _local_doctor_conflicts(scan, registry)
    errors = [item for item in conflicts if item["level"] == "error"]
    warnings = [item for item in conflicts if item["level"] != "error"]
    configured = {config.platform for config in scan.instances}
    unconfigured = sorted(set(registry.adapters) - configured)
    return {
        "instance_root": str(target.root),
        "config_root": str(store.config_root(target)),
        "implementation": i18n.t("cli.doctor.report.implementation_local"),
        "registry_available": registry.available,
        "registry_note": registry.note,
        "conflicts": conflicts,
        "summary": {"error": len(errors), "warning": len(warnings)},
        "checks": {
            "instances": len(scan.instances),
            "installed_adapters": sorted(registry.adapters),
            "unconfigured_adapters": unconfigured,
            "orphan_check": "ran" if registry.available else "skipped",
            "credential_scope": (
                i18n.t("cli.doctor.credential_scope_manifest")
                if registry.available
                else i18n.t("cli.doctor.credential_scope_all_secrets")
            ),
        },
    }
