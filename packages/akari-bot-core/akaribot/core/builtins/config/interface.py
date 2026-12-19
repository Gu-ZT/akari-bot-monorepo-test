"""配置存取接口。"""

import datetime
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any, Protocol, runtime_checkable

ALLOWED_TYPES = (bool, datetime.datetime, datetime.date, float, int, list, str)


@runtime_checkable
class ConfigSource(Protocol):
    """配置来源的读取与写入接口。"""

    @property
    def readonly(self) -> bool: ...

    def has(self, q: str, secret: bool = False, table_name: str | None = None) -> bool: ...

    def get(
        self,
        q: str,
        default: Any | None = None,
        cfg_type: type | tuple | None = None,
        secret: bool = False,
        table_name: str | None = None,
        _global: bool = False,
        _generate: bool = False,
        standalone_comment_keys: tuple[str, ...] = (),
    ) -> Any: ...

    def write(
        self,
        q: str,
        value: Any | None,
        cfg_type: type | tuple | None = None,
        secret: bool = False,
        table_name: str | None = None,
        _generate: bool = False,
        standalone_comment_keys: tuple[str, ...] = (),
    ) -> None: ...

    def delete(self, q: str, table_name: str | None = None) -> bool: ...

    def save(self) -> None: ...


_source: ConfigSource | None = None
_default_source: ConfigSource | None = None


def register_default_source(source: ConfigSource) -> None:
    """注册默认配置来源，供尚未调用 ``set_source`` 时返回。

    :param source: 默认配置来源实现。
    """
    global _default_source
    _default_source = source


def get_source() -> ConfigSource:
    """返回当前的配置来源。

    :return: 配置来源实现，尚未设置时返回已注册的默认来源。
    """
    if _source is not None:
        return _source
    if _default_source is None:
        raise RuntimeError("Default config source is not registered.")
    return _default_source


def set_source(source: ConfigSource | None) -> None:
    """设置配置来源。

    :param source: 新的配置来源，传入 ``None`` 表示恢复默认实现。
    """
    global _source
    _source = source


@contextmanager
def use_source(source: ConfigSource) -> Generator[None, None, None]:
    """在上下文内替换配置来源。

    :param source: 上下文生效期间使用的配置来源。
    """
    previous = _source
    set_source(source)
    try:
        yield
    finally:
        set_source(previous)


__all__ = [
    "ALLOWED_TYPES",
    "ConfigSource",
    "get_source",
    "register_default_source",
    "set_source",
    "use_source",
]
