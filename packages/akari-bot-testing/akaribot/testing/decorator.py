import inspect
from types import FunctionType
from typing import Callable, TypedDict

from .expectations import Expectation
from .mock.environment import MockEnvironment


class CaseEntry(TypedDict):
    """由 :func:`case` 注册的测试项。"""

    func: FunctionType
    input: str | list[str] | tuple[str, ...]
    expected: Expectation | None
    note: str | None
    timeout: float | None
    environment: MockEnvironment
    file: str | None
    line: int


_REGISTRY: list[CaseEntry] = []


def case(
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
    """快捷注册测试用例。

    ``platform``、``require_enable``、``superuser`` 与 ``admin`` 参数含义参见
    :meth:`akaribot.testing.Tester.integrate`。
    """

    environment = MockEnvironment(
        platform=platform,
        require_enable=require_enable,
        superuser=superuser,
        admin=admin,
    )

    def _decorator(fn: FunctionType):
        entry: CaseEntry = {
            "func": fn,
            "input": input_,
            "expected": expected,
            "note": note,
            "timeout": timeout,
            "environment": environment,
            "file": inspect.getsourcefile(fn),
            "line": inspect.getsourcelines(fn)[1],
        }
        _REGISTRY.append(entry)

        setattr(fn, "_casetest_meta", entry)

        return fn

    return _decorator


def get_registry() -> list[CaseEntry]:
    return list(_REGISTRY)


def func_case(fn: Callable):
    """标记函数为测试入口函数，供运行器在测试期间调用。"""
    setattr(fn, "_func_case", True)
    return fn


__all__ = ["case", "func_case", "get_registry", "CaseEntry"]
