"""Union 进程内短缓存、失效代数与变更互斥锁。"""

from __future__ import annotations

from contextlib import asynccontextmanager
import time
from typing import TYPE_CHECKING, Any

from tortoise.backends.base.client import TransactionalDBClient
from tortoise.manager import Manager
from tortoise.models import Model
from tortoise.queryset import DeleteQuery, QuerySet, UpdateQuery

from akaribot.core.runtime import LoopLocalLock

if TYPE_CHECKING:
    from .union_models import UnionBind, UnionInfo

UNION_SCOPE_SENDER = "sender"
UNION_SCOPE_TARGET = "target"

# 新建 Union ID 的域前缀。升级与转换脚本会将历史数据的平台 ID 直接沿用为 Union ID，
# 附加前缀后，新生成的 ID 不会与平台原生 ID 混淆，且可明确区分账号组与场景组。
UNION_ID_PREFIXES = {
    UNION_SCOPE_SENDER: "USID",
    UNION_SCOPE_TARGET: "UTID",
}

# Union 的绑定、合并、删除与更新属于同一变更域，共用单一进程内互斥锁。
# MySQL 路径仍会在事务内锁定核心行，兼顾 Web 与 Server 分属不同进程的场景。
_union_mutation_lock = LoopLocalLock()

# Union 进程内短缓存的有效时长（单位为秒），过期后重新查询数据库。
UNION_CACHE_TTL_SECONDS: float = 3.0
# 每个 Union 作用域缓存保留的最大条目数量，超出后按写入顺序淘汰最旧条目。
UNION_CACHE_MAX_SIZE: int = 4096


def _clone_json_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _clone_json_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clone_json_value(item) for item in value]
    return value


class _UnionScopeCache:
    __slots__ = ("by_platform_id", "union_to_platform_ids", "bound_ids", "channels")

    def __init__(self) -> None:
        self.by_platform_id: dict[str, tuple[float, dict[str, Any], dict[str, Any]]] = {}
        self.union_to_platform_ids: dict[str, set[str]] = {}
        self.bound_ids: dict[str, tuple[float, tuple[str, ...]]] = {}
        self.channels: dict[str, tuple[float, dict[str, int]]] = {}

    def clear(self) -> None:
        self.by_platform_id.clear()
        self.union_to_platform_ids.clear()
        self.bound_ids.clear()
        self.channels.clear()


_union_caches: dict[str, _UnionScopeCache] = {
    UNION_SCOPE_SENDER: _UnionScopeCache(),
    UNION_SCOPE_TARGET: _UnionScopeCache(),
}
_union_cache_generation: int = 0


def get_union_cache_generation() -> int:
    """返回 Union 缓存的变更代数，供会话快照判定进程内缓存是否已失效。"""
    return _union_cache_generation


def clear_union_cache(scope: str | None = None) -> None:
    """清空进程内 Union 缓存。

    :param scope: 限定清空的 Union 作用域，省略时清空全部作用域。
    """
    global _union_cache_generation
    _union_cache_generation += 1
    if scope is None:
        for cache in _union_caches.values():
            cache.clear()
    elif (cache := _union_caches.get(scope)) is not None:
        cache.clear()


def _invalidate_union_cache(
    scope: str,
    *,
    union_id: str | None = None,
    platform_id: str | None = None,
) -> None:
    global _union_cache_generation
    _union_cache_generation += 1
    cache = _union_caches.get(scope)
    if cache is None:
        return
    if union_id is None and platform_id is None:
        cache.clear()
        return

    affected_union_ids: set[str] = set()
    if union_id is not None:
        affected_union_ids.add(union_id)
    if platform_id is not None:
        previous = cache.by_platform_id.pop(platform_id, None)
        if previous is not None:
            previous_uid = previous[1].get("union_id")
            if previous_uid:
                affected_union_ids.add(previous_uid)
                if (members := cache.union_to_platform_ids.get(previous_uid)) is not None:
                    members.discard(platform_id)
                    if not members:
                        cache.union_to_platform_ids.pop(previous_uid, None)
        else:
            # 该平台 ID 尚未进入主键缓存，仍可能存在于绑定列表或通道缓存中。
            cache.bound_ids.clear()
            cache.channels.clear()

    for uid in affected_union_ids:
        cache.bound_ids.pop(uid, None)
        cache.channels.pop(uid, None)
        for pid in cache.union_to_platform_ids.pop(uid, ()):
            cache.by_platform_id.pop(pid, None)


def _in_db_transaction(model_cls: type[Model]) -> bool:
    try:
        db = model_cls._choose_db(False)
    except Exception:
        return True
    return isinstance(db, TransactionalDBClient)


def _snapshot_model_fields(instance: Model) -> dict[str, Any]:
    return {
        db_col: _clone_json_value(getattr(instance, field_name))
        for field_name, db_col in instance._meta.fields_db_projection.items()
    }


def _materialize_model(model_cls: type[Model], snapshot: dict[str, Any]) -> Any:
    copied = {col: _clone_json_value(val) for col, val in snapshot.items()}
    return model_cls._init_from_db(**copied)


def _trim_cache_mapping(mapping: dict, max_size: int) -> None:
    while len(mapping) >= max_size:
        oldest_key = next(iter(mapping))
        mapping.pop(oldest_key, None)


def _get_cached_union(union_cls: type[UnionInfo], platform_id: str) -> Any | None:
    cache = _union_caches.get(union_cls.union_scope)
    if cache is None:
        return None
    entry = cache.by_platform_id.get(platform_id)
    if entry is None:
        return None
    expires_at, union_snapshot, bind_snapshot = entry
    if time.monotonic() >= expires_at:
        cache.by_platform_id.pop(platform_id, None)
        uid = union_snapshot.get("union_id")
        if uid and (members := cache.union_to_platform_ids.get(uid)) is not None:
            members.discard(platform_id)
            if not members:
                cache.union_to_platform_ids.pop(uid, None)
        return None
    union_obj = _materialize_model(union_cls, union_snapshot)
    union_obj.bind = _materialize_model(union_cls.bind_model, bind_snapshot)
    return union_obj


def _store_cached_union(
    union_cls: type[UnionInfo], platform_id: str, union_obj: UnionInfo, bind_obj: UnionBind
) -> None:
    cache = _union_caches.get(union_cls.union_scope)
    if cache is None:
        return
    if platform_id not in cache.by_platform_id and len(cache.by_platform_id) >= UNION_CACHE_MAX_SIZE:
        oldest_pid = next(iter(cache.by_platform_id))
        evicted = cache.by_platform_id.pop(oldest_pid, None)
        if evicted is not None:
            evicted_uid = evicted[1].get("union_id")
            if evicted_uid and (members := cache.union_to_platform_ids.get(evicted_uid)) is not None:
                members.discard(oldest_pid)
                if not members:
                    cache.union_to_platform_ids.pop(evicted_uid, None)
    union_snapshot = _snapshot_model_fields(union_obj)
    bind_snapshot = _snapshot_model_fields(bind_obj)
    cache.by_platform_id[platform_id] = (time.monotonic() + UNION_CACHE_TTL_SECONDS, union_snapshot, bind_snapshot)
    cache.union_to_platform_ids.setdefault(union_obj.union_id, set()).add(platform_id)


def _get_cached_bound_ids(scope: str, union_id: str) -> list[str] | None:
    cache = _union_caches.get(scope)
    if cache is None:
        return None
    now = time.monotonic()
    entry = cache.bound_ids.get(union_id)
    if entry is not None:
        expires_at, bound = entry
        if now < expires_at:
            return list(bound)
        cache.bound_ids.pop(union_id, None)
    if scope == UNION_SCOPE_TARGET:
        ch_entry = cache.channels.get(union_id)
        if ch_entry is not None:
            expires_at, channels = ch_entry
            if now < expires_at:
                return list(channels.keys())
            cache.channels.pop(union_id, None)
    return None


def _store_cached_bound_ids(scope: str, union_id: str, ids: list[str]) -> None:
    cache = _union_caches.get(scope)
    if cache is None:
        return
    if union_id not in cache.bound_ids:
        _trim_cache_mapping(cache.bound_ids, UNION_CACHE_MAX_SIZE)
    cache.bound_ids[union_id] = (time.monotonic() + UNION_CACHE_TTL_SECONDS, tuple(ids))


def _get_cached_channels(union_id: str) -> dict[str, int] | None:
    cache = _union_caches.get(UNION_SCOPE_TARGET)
    if cache is None:
        return None
    entry = cache.channels.get(union_id)
    if entry is None:
        return None
    expires_at, channels = entry
    if time.monotonic() >= expires_at:
        cache.channels.pop(union_id, None)
        return None
    return dict(channels)


def _store_cached_channels(union_id: str, channels: dict[str, int]) -> None:
    cache = _union_caches.get(UNION_SCOPE_TARGET)
    if cache is None:
        return
    expires_at = time.monotonic() + UNION_CACHE_TTL_SECONDS
    if union_id not in cache.channels:
        _trim_cache_mapping(cache.channels, UNION_CACHE_MAX_SIZE)
    cache.channels[union_id] = (expires_at, dict(channels))
    if union_id not in cache.bound_ids:
        _trim_cache_mapping(cache.bound_ids, UNION_CACHE_MAX_SIZE)
    cache.bound_ids[union_id] = (expires_at, tuple(channels.keys()))


class _UnionCacheUpdateQuery(UpdateQuery):
    async def _execute(self) -> int:
        try:
            return await super()._execute()
        finally:
            scope = getattr(self.model, "union_scope", None)
            if scope:
                _invalidate_union_cache(scope)


class _UnionCacheDeleteQuery(DeleteQuery):
    async def _execute(self) -> int:
        try:
            return await super()._execute()
        finally:
            scope = getattr(self.model, "union_scope", None)
            if scope:
                _invalidate_union_cache(scope)


class _UnionCacheQuerySet(QuerySet):
    def update(self, **kwargs: Any) -> UpdateQuery:
        return _UnionCacheUpdateQuery(
            db=self._db,
            model=self.model,
            update_kwargs=kwargs,
            q_objects=self._q_objects,
            annotations=self._annotations,
            custom_filters=self._custom_filters,
            limit=self._limit,
            orderings=self._orderings,
        )

    def delete(self) -> DeleteQuery:
        return _UnionCacheDeleteQuery(
            db=self._db,
            model=self.model,
            q_objects=self._q_objects,
            annotations=self._annotations,
            custom_filters=self._custom_filters,
            limit=self._limit,
            orderings=self._orderings,
        )


class _UnionCacheManager(Manager):
    def get_queryset(self) -> QuerySet:
        return _UnionCacheQuerySet(self._model)


class _InvalidatingBulkQuery:
    def __init__(self, query: Any, scope: str) -> None:
        self._query = query
        self._scope = scope

    def __await__(self):
        async def _run():
            try:
                return await self._query
            finally:
                _invalidate_union_cache(self._scope)

        return _run().__await__()

    def __getattr__(self, item: str) -> Any:
        return getattr(self._query, item)


@asynccontextmanager
async def union_mutation(scope: str | None = None):
    """串行执行一段 Union 状态变更。调用方不得在其内部再次进入该上下文。"""
    async with _union_mutation_lock:
        try:
            yield
        finally:
            # 事务提交或回滚后统一刷新缓存，防止并发读入旧快照后滞留。
            clear_union_cache(scope)
