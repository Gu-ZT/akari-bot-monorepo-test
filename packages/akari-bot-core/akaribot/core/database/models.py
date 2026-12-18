"""核心数据库模型汇总入口，供 Tortoise 模型发现与各子系统统一导入。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from akaribot.core.config.base import BaseConfig

if TYPE_CHECKING:
    default_locale: str
from .base import DBModel, extract_session_id
from .queue_models import JobQueuePeersTable, JobQueuesTable
from .runtime_models import (
    AnalyticsData,
    DBVersion,
    MaliciousLoginRecords,
    ModuleStatus,
    SchemaMigration,
    StoredData,
    UnfriendlyActionRecords,
)
from .union_cache import (
    UNION_CACHE_MAX_SIZE,
    UNION_CACHE_TTL_SECONDS,
    UNION_ID_PREFIXES,
    UNION_SCOPE_SENDER,
    UNION_SCOPE_TARGET,
    clear_union_cache,
    get_union_cache_generation,
    union_mutation,
)
from .union_models import (
    SenderUnionBind,
    SenderUnionInfo,
    TargetUnionBind,
    TargetUnionInfo,
    UnionBind,
    UnionDeleteBlocked,
    UnionInfo,
    backfill_union_binds,
    collect_union_conflicts,
    delete_union_references,
    get_table_name,
    get_union_module_name,
    inherit_banned_union_refs,
    iter_union_models,
    iter_union_reference_models,
    migrate_unbound_union_references,
    migrate_union_references,
    migrate_union_tables,
    move_union_rows,
    new_union_id,
    normalize_peer_bots,
    register_module_alias_resolver,
    remove_sender_union_refs,
    rewrite_sender_union_refs,
    validate_union_delete,
)


# 保持类型转换器与公开导出路径中的模块路径一致。
SenderUnionInfo.__module__ = __name__
TargetUnionInfo.__module__ = __name__


def __getattr__(name: str):
    if name == "default_locale":
        return BaseConfig.default_locale
    from . import union_cache, union_models

    if name in union_models.__dict__:
        return union_models.__dict__[name]
    if name in union_cache.__dict__:
        return union_cache.__dict__[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "AnalyticsData",
    "DBModel",
    "DBVersion",
    "JobQueuePeersTable",
    "JobQueuesTable",
    "MaliciousLoginRecords",
    "ModuleStatus",
    "SchemaMigration",
    "SenderUnionBind",
    "SenderUnionInfo",
    "StoredData",
    "TargetUnionBind",
    "TargetUnionInfo",
    "UNION_CACHE_MAX_SIZE",
    "UNION_CACHE_TTL_SECONDS",
    "UNION_ID_PREFIXES",
    "UNION_SCOPE_SENDER",
    "UNION_SCOPE_TARGET",
    "UnfriendlyActionRecords",
    "UnionBind",
    "UnionDeleteBlocked",
    "UnionInfo",
    "backfill_union_binds",
    "clear_union_cache",
    "collect_union_conflicts",
    "delete_union_references",
    "extract_session_id",
    "get_table_name",
    "get_union_cache_generation",
    "get_union_module_name",
    "inherit_banned_union_refs",
    "iter_union_models",
    "iter_union_reference_models",
    "migrate_unbound_union_references",
    "migrate_union_references",
    "migrate_union_tables",
    "move_union_rows",
    "new_union_id",
    "normalize_peer_bots",
    "register_module_alias_resolver",
    "remove_sender_union_refs",
    "rewrite_sender_union_refs",
    "union_mutation",
    "validate_union_delete",
]
