import asyncio
import inspect
import traceback
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Any

from akaribot.core.logger import Logger
from .expectations import Expectation
from .mock.config import mock_config
from .mock.environment import MockEnvironment
from .process import run_test_case


class Tester:
    def __init__(self, name: str | None = None):
        self.name = name
        self._entries: list[dict] = []
        self._results: list[dict] = []
        self._progress_event = asyncio.Event()
        self._progress_revision = 0
        self.is_ci: bool = False

    async def _wait_for_progress(self, after_revision: int) -> int:
        while self._progress_revision <= after_revision:
            await self._progress_event.wait()
            self._progress_event.clear()
        return self._progress_revision

    def _notify_progress(self) -> None:
        self._progress_revision += 1
        self._progress_event.set()

    def mock_config(self, config_cls: type, /, **values: Any) -> AbstractContextManager[None]:
        """返回在进程内临时覆盖配置项的上下文管理器。"""
        return mock_config(config_cls, **values)

    async def test(
        self,
        func: Callable,
        note: str | None = None,
    ):
        """运行纯函数测试，直接调用传入的可调用对象并记录判定结果。

        :param func: 测试函数或 Predicate，返回 True 表示通过，False 表示失败。
        :param note: 额外说明。
        :return: 测试结果字典。
        """
        # Predicate 等可调用对象缺少 __name__ 属性，回退至其类名。
        Logger.trace(f"[{self.name}] test: {note or getattr(func, '__name__', type(func).__name__)}")

        frame = inspect.stack()[1]
        entry_meta = {
            "type": "unit",
            "expected": func,
            "note": note,
            "timeout": None,
            "file": frame.filename,
            "line": frame.lineno,
        }
        self._entries.append(entry_meta)

        try:
            result = func()
            # 统一判断返回值是否可等待，确保 lambda、partial 与异步可调用对象均会真实执行。
            if inspect.isawaitable(result):
                result = await result
        except (asyncio.CancelledError, KeyboardInterrupt, SystemExit, GeneratorExit):
            # Cancellation and process-control signals belong to the runner, not
            # to an individual assertion result.
            raise
        except BaseException as exception:
            final = {
                "type": "unit",
                "input": None,
                "output": None,
                "action": [],
                "expected": func,
                "match": False,
                "note": note,
                "exception_type": type(exception).__name__,
                "exception_message": str(exception),
                "traceback": traceback.format_exc(),
            }
            self._results.append(final)
            self._notify_progress()
            return final

        passed = bool(result)
        final = {
            "type": "unit",
            "input": None,
            "output": None,
            "action": [],
            "expected": func,
            "match": passed,
            "note": note,
        }
        self._results.append(final)
        self._notify_progress()
        return final

    async def integrate(
        self,
        input_: str | list[str] | tuple[str, ...],
        expected: Expectation | None = None,
        note: str | None = None,
        timeout: float | None = None,
        *,
        platform: str | None = None,
        require_enable: bool = False,
        superuser: bool = True,
        admin: bool = True,
    ):
        """注册并运行一条交互式集成测试。

        :param input_: 测试输入消息或消息序列。
        :param expected: 期望匹配器，为 None 时需要人工复核。
        :param note: 额外说明。
        :param timeout: 超时时间（秒），为 None 时不限制执行时间。
        :param platform: 会话使用的场景前缀（例如 ``QQ|Group``），默认沿用 ``TEST``。
        :param require_enable: 是否按场景实际的模块启用状态过滤，默认预先启用全部模块。
        :param superuser: 测试发送者是否为超级用户。
        :param admin: 测试发送者是否具备场景管理员身份。
        """
        Logger.trace(f"[{self.name}] expect: {input_} - {note or ''}")

        environment = MockEnvironment(
            platform=platform,
            require_enable=require_enable,
            superuser=superuser,
            admin=admin,
        )
        frame = inspect.stack()[1]
        entry_meta = {
            "type": "integration",
            "input": input_,
            "expected": expected,
            "note": note,
            "timeout": timeout,
            "environment": environment,
            "file": frame.filename,
            "line": frame.lineno,
        }
        self._entries.append(entry_meta)

        result = await run_test_case(
            input_, expected=expected, is_ci=self.is_ci, timeout=timeout, environment=environment
        )

        if "timeout" in result or "exception" in result and not isinstance(expected, Expectation):
            result.update({"type": "integration", "expected": expected, "match": False, "note": note})
            self._results.append(result)
            self._notify_progress()
            return result

        if not expected:
            match = None
        elif isinstance(expected, Expectation):
            match = await expected.match(result)

        result.update(
            {
                "type": "integration",
                "input": input_,
                "expected": expected,
                "match": match,
                "note": note,
            }
        )
        if match and "exception" in result:
            result.pop("traceback", None)

        self._results.append(result)
        self._notify_progress()
        return result

    def get_entries(self) -> list[dict]:
        return list(self._entries)

    def get_results(self) -> list[dict]:
        return list(self._results)


__all__ = ["Tester"]
