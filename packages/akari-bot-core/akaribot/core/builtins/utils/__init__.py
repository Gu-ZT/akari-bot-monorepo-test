"""内置工具模块，提供命令前缀和确认词等系统级配置。"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from typing import overload

from akaribot.core.config.base import CoreConfig
from akaribot.core.constants.default import (
    command_prefix_default,
    confirm_command_default,
)
from akaribot.core.utils.func import unique_list


def get_confirm_command() -> list[str]:
    """按当前配置返回去重后的确认词列表，末尾固定附加 ⭕ 符号。"""
    return unique_list(filter(str.strip, CoreConfig.confirm_command) or confirm_command_default) + ["⭕"]


def get_command_prefix() -> list[str]:
    """按当前配置返回去重后的命令前缀列表。"""
    return unique_list(filter(str.strip, CoreConfig.command_prefix) or command_prefix_default)


class LiveConfigSequence(Sequence[str]):
    """按当前配置动态求值的只读字符串序列代理。"""

    # 外部模块常以 from ... import 绑定该对象，代理在每次读取时动态求值，使配置热更新与测试覆盖即时生效。

    def __init__(self, loader: Callable[[], list[str]]) -> None:
        self._loader = loader

    def _values(self) -> list[str]:
        return self._loader()

    @overload
    def __getitem__(self, index: int) -> str: ...

    @overload
    def __getitem__(self, index: slice) -> list[str]: ...

    def __getitem__(self, index: int | slice) -> str | list[str]:
        return self._values()[index]

    def __len__(self) -> int:
        return len(self._values())

    def __iter__(self) -> Iterator[str]:
        return iter(self._values())

    def __contains__(self, item: object) -> bool:
        return item in self._values()

    def __bool__(self) -> bool:
        return bool(self._values())

    def __eq__(self, other: object) -> bool:
        if isinstance(other, LiveConfigSequence):
            return self._values() == other._values()
        if isinstance(other, list):
            return self._values() == other
        return NotImplemented

    def __add__(self, other: list[str] | tuple[str, ...]) -> list[str]:
        if isinstance(other, list):
            return self._values() + other
        if isinstance(other, tuple):
            return self._values() + list(other)
        return NotImplemented

    def __radd__(self, other: list[str] | tuple[str, ...]) -> list[str]:
        if isinstance(other, list):
            return other + self._values()
        if isinstance(other, tuple):
            return list(other) + self._values()
        return NotImplemented

    def __copy__(self) -> list[str]:
        return self._values()

    def __deepcopy__(self, _memo: dict) -> list[str]:
        return self._values()

    def __repr__(self) -> str:
        return repr(self._values())


confirm_command: Sequence[str] = LiveConfigSequence(get_confirm_command)
command_prefix: Sequence[str] = LiveConfigSequence(get_command_prefix)

__all__ = ["confirm_command", "command_prefix", "get_confirm_command", "get_command_prefix"]
