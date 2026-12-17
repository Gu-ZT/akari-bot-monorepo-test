"""TUI 统一的 CLI 子进程客户端与公共数据规范化工具。

集中管理子进程构造、实例根目录解析、JSON 输出提取、尾部截断与标准操作结果封装，
供各页面 ``Subprocess*Source`` 共用。
"""

from __future__ import annotations

import asyncio
import json
import signal
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from akaribot.cli import i18n, invocation
from akaribot.cli.tui import context

DEFAULT_TAIL_LIMIT = 400
DEFAULT_QUERY_TIMEOUT = 120.0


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
    :return: 首个命中的非空值，否则返回默认值。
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
        self._runner = runner or subprocess.run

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
                "timeout", argv, f"{' '.join(argv)} timed out after {limit:g}s", timeout=limit, cause=error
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
                tail_text(stderr) or tail_text(stdout) or f"exit {completed.returncode}",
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
                "empty output",
                returncode=completed.returncode,
                stdout=stdout,
                stderr=stderr,
            ) from None
        if expect_mapping and not isinstance(payload, Mapping):
            raise CliClientError(
                "bad_payload",
                argv,
                "not an object",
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
        """异步启动 CLI 子进程供流式读取或长驻服务使用。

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
