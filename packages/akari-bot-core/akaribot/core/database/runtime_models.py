"""核心运行时状态、统计、安全审计与数据库迁移记录模型。"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import cast

from tortoise import fields
from tortoise.functions import Count
from tortoise.transactions import in_transaction

from .base import DBModel
from .union_models import TargetUnionInfo


class StoredData(DBModel):
    """持久化数据存储。

    :param stored_key: 存储键名。
    :param value: 存储值。
    """

    stored_key = fields.CharField(max_length=512, primary_key=True)
    value = fields.JSONField(default=[])

    class Meta(DBModel.Meta):
        abstract = False
        table = "stored_data"


class AnalyticsData(DBModel):
    """统计数据。

    :param module_name: 模块名称。
    :param module_type: 模块类型。
    :param target_id: 场景 ID。
    :param sender_id: 用户 ID。
    :param target_union_id: 场景所属 Union ID。
    :param sender_union_id: 用户所属 Union ID。
    :param command: 命令名称。
    :param timestamp: 时间戳。
    """

    id = fields.IntField(primary_key=True)
    module_name = fields.CharField(max_length=512)
    module_type = fields.CharField(max_length=512)
    target_id = fields.CharField(max_length=512)
    sender_id = fields.CharField(max_length=512, null=True, default=None)
    target_union_id = fields.CharField(max_length=512, null=True, default=None)
    sender_union_id = fields.CharField(max_length=512, null=True, default=None)
    command = fields.TextField()
    # 统计命令按时间区间频繁聚合，缺少索引时每次均会全表扫描。
    timestamp = fields.DatetimeField(auto_now_add=True, db_index=True)

    class Meta(DBModel.Meta):
        abstract = False
        table = "analytics_data"

    @classmethod
    async def get_data_by_times(cls, new, old, module_name=None):
        """按时间范围获取统计数据。"""
        query = cls.filter(timestamp__gte=old, timestamp__lte=new)
        if module_name is not None:
            query = query.filter(module_name=module_name)
        return await query.all()

    @classmethod
    async def get_values_by_times(cls, new, old, module_name=None):
        """按时间范围获取数值。"""
        query = cls.filter(timestamp__gte=old, timestamp__lte=new)
        if module_name is not None:
            query = query.filter(module_name=module_name)
        return await query.values()

    @classmethod
    async def get_count_by_times(cls, new, old, module_name=None):
        """按时间范围统计数量。"""
        query = cls.filter(timestamp__gte=old, timestamp__lte=new)
        if module_name is not None:
            query = query.filter(module_name=module_name)
        return await query.count()

    @classmethod
    async def get_modules_count(cls):
        """获取按模块统计的数量。"""
        analytics = await cls.all().values("module_name")
        module_counter = Counter([entry["module_name"] for entry in analytics])
        return dict(module_counter)

    @classmethod
    async def get_modules_count_by_times(cls, new, old) -> dict[str, int]:
        """按时间区间统计各模块的调用次数。

        :param new: 区间终点（包含边界）。
        :param old: 区间起点（包含边界）。
        :return: 模块名称到调用次数的映射。
        """
        rows = (
            await cls.filter(timestamp__gte=old, timestamp__lte=new)
            .group_by("module_name")
            .annotate(count=Count("id"))
            .values("module_name", "count")
        )
        return {row["module_name"]: row["count"] for row in rows if row["module_name"] is not None}


class ModuleStatus(DBModel):
    """模块状态。

    :param module_name: 模块名称。
    :param load: 是否已加载。
    """

    module_name = fields.CharField(primary_key=True, max_length=255, unique=True)
    load = fields.BooleanField(default=False)

    class Meta(DBModel.Meta):
        abstract = False
        table = "module_status"

    @classmethod
    async def init_modules(cls, modules_list: list[str], module_aliases: dict[str, list[str]] | None = None):
        """初始化模块状态记录。"""
        async with in_transaction("default"):
            existing = dict(await cls.all().values_list("module_name", "load"))
            existing_set = set(existing)
            input_set = set(modules_list)

            to_add = input_set.difference(existing_set)
            to_remove = existing_set.difference(input_set)

            if to_add:
                migrated_load = {}
                for module_name in to_add:
                    for alias in (module_aliases or {}).get(module_name, []):
                        if alias in existing:
                            migrated_load[module_name] = existing[alias]
                            break
                await cls.bulk_create([cls(module_name=m, load=migrated_load.get(m, True)) for m in to_add])

            if to_remove:
                await cls.filter(module_name__in=to_remove).delete()

    @classmethod
    async def set_module_loaded(cls, module_name: str, load: bool = True):
        """设置模块的加载状态。"""
        module = await cls.filter(module_name=module_name).first()
        if module:
            module.load = load
            await module.save()
        else:
            raise ValueError(f"Module '{module_name}' not found")

    @classmethod
    async def get_all_modules(cls) -> list[str]:
        """获取全部模块状态。"""
        return cast(list[str], await cls.all().values_list("module_name", flat=True))

    @classmethod
    async def get_loaded_modules(cls) -> list[str]:
        """获取已加载的模块列表。"""
        return cast(list[str], await cls.filter(load=True).values_list("module_name", flat=True))

    @classmethod
    async def get_unloaded_modules(cls) -> list[str]:
        """获取未加载的模块列表。"""
        return cast(list[str], await cls.filter(load=False).values_list("module_name", flat=True))


class DBVersion(DBModel):
    """数据库版本。

    :param version: 数据库版本号。
    """

    version = fields.IntField(primary_key=True)

    class Meta(DBModel.Meta):
        abstract = False
        table = "database_version"


class UnfriendlyActionRecords(DBModel):
    """不友好行为记录。

    :param target_id: 场景 ID。
    :param sender_id: 用户 ID。
    :param target_union_id: 场景所属 Union ID。
    :param sender_union_id: 用户所属 Union ID。
    :param action: 行为类型。
    :param detail: 行为详情。
    :param timestamp: 时间戳。
    """

    id = fields.IntField(primary_key=True)
    target_id = fields.CharField(max_length=512)
    sender_id = fields.CharField(max_length=512)
    target_union_id = fields.CharField(max_length=512, null=True, default=None)
    sender_union_id = fields.CharField(max_length=512, null=True, default=None)
    action = fields.CharField(max_length=512)
    detail = fields.CharField(max_length=512)
    timestamp = fields.DatetimeField(auto_now_add=True)

    class Meta(DBModel.Meta):
        abstract = False
        table = "unfriendly_actions"

    @classmethod
    async def check_mute(cls, target_id) -> bool:
        """检查场景的禁止发言行为记录是否触发阈值。

        满足以下任一条件时返回 ``True``，否则返回 ``False``：

        - 场景在过去 5 天内有超过 5 条记录。
        - 场景内单个用户在过去 1 天内有至少 3 条记录。
        - 场景内不同用户在过去 1 天内合计有至少 3 名用户的记录。
        """
        target_union_info = await TargetUnionInfo.resolve_union(target_id, create=False)
        if target_union_info:
            records = await cls.filter(target_union_id=target_union_info.union_id, action="mute").all()
        else:
            records = await cls.filter(target_id=target_id, action="mute").all()
        unfriendly_list = [
            record
            for record in records
            if (datetime.now(UTC) - record.timestamp).total_seconds() < 432000  # 5 天对应的秒数。
        ]

        if len(unfriendly_list) > 5:
            return True

        count = {}
        for record in unfriendly_list:
            if (datetime.now(UTC) - record.timestamp).total_seconds() < 86400:  # 1 天对应的秒数。
                key = record.sender_union_id or record.sender_id
                count[key] = count.get(key, 0) + 1

        if len(count) >= 3 or any(c >= 3 for c in count.values()):
            return True

        return False


class MaliciousLoginRecords(DBModel):
    """恶意登录行为记录。

    :param id: 记录 ID。
    :param ip_address: IP 地址。
    :param blocked_until: 封禁截止时间。
    :param created_date: 创建日期。
    """

    id = fields.IntField(primary_key=True)
    ip_address = fields.CharField(max_length=45)
    blocked_until = fields.DatetimeField()
    created_date = fields.DatetimeField(auto_now_add=True)

    class Meta(DBModel.Meta):
        abstract = False
        table = "malicious_login"

    @classmethod
    async def check_blocked(cls, ip_address: str) -> bool:
        """检查登录来源是否已被封禁拦截。"""
        return await cls.filter(ip_address=ip_address, blocked_until__gt=datetime.now(UTC)).exists()


class SchemaMigration(DBModel):
    """已应用的数据库迁移记录。

    每个成员包的每条迁移记录（revision）在此各记录一行，取代全局唯一的数据库版本号。

    MySQL 的 DDL 会自动提交，无法将“执行 DDL”与“写入版本记录”纳入同一事务，因此判断某条
    revision 是否已应用仅查询该表，迁移必须自行保证幂等性。

    :param package: 包名，``core`` 或其他包名。
    :param revision: revision 标识符。
    :param applied_at: 应用时间。
    :param checksum: 迁移文件源码的 SHA-256 哈希值，用于发现已应用的迁移被修改。
    """

    package = fields.CharField(max_length=255)
    revision = fields.CharField(max_length=255)
    applied_at = fields.DatetimeField(auto_now_add=True)
    checksum = fields.CharField(max_length=64, null=True)

    class Meta(DBModel.Meta):
        abstract = False
        table = "schema_migrations"
        unique_together = (("package", "revision"),)
