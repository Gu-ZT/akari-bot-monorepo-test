"""零 ORM 依赖的 Union 轻量快照模型与客户端短期缓存。"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Mapping
from copy import deepcopy
import time
from typing import Any, Self

from attrs import define, field

from akaribot.core.config.base import BaseConfig

# 客户端 Union 快照缓存有效期（3 s），平衡热点会话延迟与服务端变更可见性。
UNION_SNAPSHOT_CACHE_TTL_SECONDS = 3.0
# 客户端 Union 快照缓存上限（各 2048 项），防止长驻平台进程内存无限增长。
UNION_SNAPSHOT_CACHE_MAX_SIZE = 2048

_target_snapshot_cache: OrderedDict[str, tuple[float, TargetUnionSnapshot]] = OrderedDict()
_sender_snapshot_cache: OrderedDict[str, tuple[float, SenderUnionSnapshot]] = OrderedDict()


def _default_locale() -> str:
    return BaseConfig.default_locale


@define(slots=True)
class UnionBindSnapshot:
    """轻量级场景绑定快照，仅提供消息通道编号。"""

    channel_id: int = 1


@define
class TargetUnionSnapshot:
    """零 ORM 依赖的场景 Union 只读快照。"""

    union_id: str = ""
    locale: str = field(factory=_default_locale)
    blocked: bool = False
    muted: bool = False
    modules: list[str] = field(factory=list)
    custom_admins: list[str] = field(factory=list)
    banned_users: list[str] = field(factory=list)
    target_data: dict[str, Any] = field(factory=dict)
    channel_id: int = 1
    markdown: bool = False
    dark_mode: bool = False
    timezone_offset: str | None = None

    def __attrs_post_init__(self) -> None:
        if not self.locale:
            self.locale = _default_locale()
        self.modules = list(self.modules or [])
        self.custom_admins = list(self.custom_admins or [])
        self.banned_users = list(self.banned_users or [])
        self.target_data = deepcopy(dict(self.target_data or {}))
        self.channel_id = int(self.channel_id or 1)
        if self.timezone_offset is None:
            raw_offset = self.target_data.get("timezone_offset")
            self.timezone_offset = str(raw_offset) if raw_offset not in (None, "") else None
        elif "timezone_offset" not in self.target_data:
            self.target_data["timezone_offset"] = self.timezone_offset
        if not self.markdown:
            self.markdown = bool(self.target_data.get("markdown", self.target_data.get("use_markdown", False)))
        if not self.dark_mode:
            self.dark_mode = bool(self.target_data.get("dark_mode", False))

    @property
    def bind(self) -> UnionBindSnapshot:
        """提供与 ORM 模型兼容的绑定通道视图。"""
        return UnionBindSnapshot(channel_id=self.channel_id)

    def to_dict(self) -> dict[str, Any]:
        """转换为可跨进程 JSON 序列化的普通字典。"""
        return {
            "union_id": self.union_id,
            "locale": self.locale,
            "blocked": self.blocked,
            "muted": self.muted,
            "modules": list(self.modules),
            "custom_admins": list(self.custom_admins),
            "banned_users": list(self.banned_users),
            "target_data": deepcopy(self.target_data),
            "channel_id": self.channel_id,
            "markdown": self.markdown,
            "dark_mode": self.dark_mode,
            "timezone_offset": self.timezone_offset,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Self:
        """从序列化字典恢复场景 Union 快照，兼容仅包含 union_id 的旧格式数据。"""
        raw_target_data = data.get("target_data")
        target_data = deepcopy(dict(raw_target_data)) if isinstance(raw_target_data, Mapping) else {}
        raw_offset = data.get("timezone_offset", target_data.get("timezone_offset"))
        return cls(
            union_id=str(data.get("union_id") or ""),
            locale=str(data.get("locale") or _default_locale()),
            blocked=bool(data.get("blocked", False)),
            muted=bool(data.get("muted", False)),
            modules=list(data.get("modules") or []),
            custom_admins=list(data.get("custom_admins") or []),
            banned_users=list(data.get("banned_users") or []),
            target_data=target_data,
            channel_id=int(data.get("channel_id") or 1),
            markdown=bool(data.get("markdown", target_data.get("markdown", target_data.get("use_markdown", False)))),
            dark_mode=bool(data.get("dark_mode", target_data.get("dark_mode", False))),
            timezone_offset=str(raw_offset) if raw_offset not in (None, "") else None,
        )

    @classmethod
    def from_orm(cls, obj: Any) -> Self:
        """从 ORM 模型、既有快照或轻量代理对象提取场景 Union 快照。"""
        if isinstance(obj, cls):
            return cls.from_dict(obj.to_dict())
        raw_target_data = getattr(obj, "target_data", None)
        target_data = deepcopy(dict(raw_target_data)) if isinstance(raw_target_data, Mapping) else {}
        bind = getattr(obj, "bind", None)
        channel_id = int(getattr(bind, "channel_id", getattr(obj, "channel_id", 1)) or 1)
        raw_offset = getattr(obj, "timezone_offset", target_data.get("timezone_offset"))
        markdown_default = target_data.get("markdown", target_data.get("use_markdown", False))
        dark_mode_default = target_data.get("dark_mode", False)
        return cls(
            union_id=str(getattr(obj, "union_id", "") or ""),
            locale=str(getattr(obj, "locale", None) or _default_locale()),
            blocked=bool(getattr(obj, "blocked", False)),
            muted=bool(getattr(obj, "muted", False)),
            modules=list(getattr(obj, "modules", None) or []),
            custom_admins=list(getattr(obj, "custom_admins", None) or []),
            banned_users=list(getattr(obj, "banned_users", None) or []),
            target_data=target_data,
            channel_id=channel_id,
            markdown=bool(getattr(obj, "markdown", markdown_default)),
            dark_mode=bool(getattr(obj, "dark_mode", dark_mode_default)),
            timezone_offset=str(raw_offset) if raw_offset not in (None, "") else None,
        )


@define
class SenderUnionSnapshot:
    """零 ORM 依赖的用户 Union 只读快照。"""

    union_id: str = ""
    blocked: bool = False
    trusted: bool = False
    superuser: bool = False
    warns: int = 0
    petal: int = 0
    sender_data: dict[str, Any] = field(factory=dict)
    markdown: bool = True
    dark_mode: bool = False
    timezone_offset: str | None = None

    def __attrs_post_init__(self) -> None:
        self.sender_data = deepcopy(dict(self.sender_data or {}))
        self.warns = int(self.warns or 0)
        self.petal = int(self.petal or 0)
        if self.timezone_offset is None:
            raw_offset = self.sender_data.get("timezone_offset")
            self.timezone_offset = str(raw_offset) if raw_offset not in (None, "") else None
        elif "timezone_offset" not in self.sender_data:
            self.sender_data["timezone_offset"] = self.timezone_offset
        if "use_markdown" in self.sender_data and self.markdown is True:
            self.markdown = bool(self.sender_data["use_markdown"])
        elif "markdown" in self.sender_data and self.markdown is True:
            self.markdown = bool(self.sender_data["markdown"])
        elif self.markdown is False and "use_markdown" not in self.sender_data:
            self.sender_data["use_markdown"] = False
        if "dark_mode" in self.sender_data and not self.dark_mode:
            self.dark_mode = bool(self.sender_data["dark_mode"])
        elif self.dark_mode and "dark_mode" not in self.sender_data:
            self.sender_data["dark_mode"] = True

    def to_dict(self) -> dict[str, Any]:
        """转换为可跨进程 JSON 序列化的普通字典。"""
        return {
            "union_id": self.union_id,
            "blocked": self.blocked,
            "trusted": self.trusted,
            "superuser": self.superuser,
            "warns": self.warns,
            "petal": self.petal,
            "sender_data": deepcopy(self.sender_data),
            "markdown": self.markdown,
            "dark_mode": self.dark_mode,
            "timezone_offset": self.timezone_offset,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Self:
        """从序列化字典恢复用户 Union 快照，兼容仅包含 union_id 的旧格式数据。"""
        raw_sender_data = data.get("sender_data")
        sender_data = deepcopy(dict(raw_sender_data)) if isinstance(raw_sender_data, Mapping) else {}
        raw_offset = data.get("timezone_offset", sender_data.get("timezone_offset"))
        markdown_default = sender_data.get("use_markdown", sender_data.get("markdown", True))
        return cls(
            union_id=str(data.get("union_id") or ""),
            blocked=bool(data.get("blocked", False)),
            trusted=bool(data.get("trusted", False)),
            superuser=bool(data.get("superuser", False)),
            warns=int(data.get("warns") or 0),
            petal=int(data.get("petal") or 0),
            sender_data=sender_data,
            markdown=bool(data.get("markdown", markdown_default)),
            dark_mode=bool(data.get("dark_mode", sender_data.get("dark_mode", False))),
            timezone_offset=str(raw_offset) if raw_offset not in (None, "") else None,
        )

    @classmethod
    def from_orm(cls, obj: Any) -> Self:
        """从 ORM 模型、既有快照或轻量代理对象提取用户 Union 快照。"""
        if isinstance(obj, cls):
            return cls.from_dict(obj.to_dict())
        raw_sender_data = getattr(obj, "sender_data", None)
        sender_data = deepcopy(dict(raw_sender_data)) if isinstance(raw_sender_data, Mapping) else {}
        raw_offset = getattr(obj, "timezone_offset", sender_data.get("timezone_offset"))
        markdown_default = sender_data.get("use_markdown", sender_data.get("markdown", True))
        dark_mode_default = sender_data.get("dark_mode", False)
        return cls(
            union_id=str(getattr(obj, "union_id", "") or ""),
            blocked=bool(getattr(obj, "blocked", False)),
            trusted=bool(getattr(obj, "trusted", False)),
            superuser=bool(getattr(obj, "superuser", False)),
            warns=int(getattr(obj, "warns", 0) or 0),
            petal=int(getattr(obj, "petal", 0) or 0),
            sender_data=sender_data,
            markdown=bool(getattr(obj, "markdown", markdown_default)),
            dark_mode=bool(getattr(obj, "dark_mode", dark_mode_default)),
            timezone_offset=str(raw_offset) if raw_offset not in (None, "") else None,
        )


def _get_cached_snapshot(
    cache: OrderedDict[str, tuple[float, Any]],
    key: str,
    *,
    now: float | None = None,
) -> Any | None:
    if not key:
        return None
    entry = cache.get(key)
    if entry is None:
        return None
    timestamp, snapshot = entry
    current = time.monotonic() if now is None else now
    if current - timestamp > UNION_SNAPSHOT_CACHE_TTL_SECONDS:
        cache.pop(key, None)
        return None
    cache.move_to_end(key)
    return type(snapshot).from_dict(snapshot.to_dict())


def _store_cached_snapshot(
    cache: OrderedDict[str, tuple[float, Any]],
    key: str,
    snapshot: Any,
    *,
    now: float | None = None,
) -> None:
    if not key:
        return
    current = time.monotonic() if now is None else now
    cache[key] = (current, type(snapshot).from_dict(snapshot.to_dict()))
    cache.move_to_end(key)
    while len(cache) > UNION_SNAPSHOT_CACHE_MAX_SIZE:
        cache.popitem(last=False)


def get_cached_target_snapshot(target_id: str, *, now: float | None = None) -> TargetUnionSnapshot | None:
    """在短期缓存窗口内读取场景 Union 快照副本。"""
    return _get_cached_snapshot(_target_snapshot_cache, target_id, now=now)


def get_cached_sender_snapshot(sender_id: str, *, now: float | None = None) -> SenderUnionSnapshot | None:
    """在短期缓存窗口内读取用户 Union 快照副本。"""
    return _get_cached_snapshot(_sender_snapshot_cache, sender_id, now=now)


def store_cached_target_snapshot(
    target_id: str,
    snapshot: TargetUnionSnapshot,
    *,
    now: float | None = None,
) -> None:
    """将场景 Union 快照副本写入客户端短期缓存。"""
    _store_cached_snapshot(_target_snapshot_cache, target_id, snapshot, now=now)


def store_cached_sender_snapshot(
    sender_id: str,
    snapshot: SenderUnionSnapshot,
    *,
    now: float | None = None,
) -> None:
    """将用户 Union 快照副本写入客户端短期缓存。"""
    _store_cached_snapshot(_sender_snapshot_cache, sender_id, snapshot, now=now)


def clear_union_snapshot_cache() -> None:
    """清空客户端的全部 Union 快照缓存。"""
    _target_snapshot_cache.clear()
    _sender_snapshot_cache.clear()


__all__ = [
    "UNION_SNAPSHOT_CACHE_MAX_SIZE",
    "UNION_SNAPSHOT_CACHE_TTL_SECONDS",
    "SenderUnionSnapshot",
    "TargetUnionSnapshot",
    "UnionBindSnapshot",
    "clear_union_snapshot_cache",
    "get_cached_sender_snapshot",
    "get_cached_target_snapshot",
    "store_cached_sender_snapshot",
    "store_cached_target_snapshot",
]
