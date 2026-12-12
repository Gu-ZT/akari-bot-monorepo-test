"""核心表的 v3 变更，将数据关联主键由平台 ID 改为 union。

平台场景可能更换账号，数据若以平台 ID 为主键，更换账号即等同于更换用户。改为关联 union 后，多个平台身份可以共享
同一份数据。核心两张表随之重命名以与模型名称一致，统计与审计表则保留原始 ID 并另增 union 列，历史
记录不受影响。
"""

from __future__ import annotations

from akaribot.core.database.migration import MigrationContext
from akaribot.core.database.models import TargetUnionBind, TargetUnionInfo, backfill_union_binds

REVISION = "0003_union_core"
DEPENDS_ON = "0002_banned_users_and_nullable_sender"

# 旧名到新名映射。若表已由 generate_schemas 按新模型创建，必须先移除该空表再重命名。
CORE_RENAME_TABLES = {
    "sender_info": "sender_union_info",
    "target_info": "target_union_info",
}

# 主键列改为 union_id。历史数据的 union ID 沿用原平台 ID，因此仅需要重命名。
CORE_RENAME_COLUMNS = {
    "sender_id": ["sender_union_info"],
    "target_id": ["target_union_info"],
}

# 统计与审计表保留原始 ID，另增 union 列用于聚合。
UNION_RECORD_TABLES = ["analytics_data", "unfriendly_actions"]

# 轮询与区间统计所需的索引。由于 job_queues 每 100 毫秒被轮询一次，且 analytics_data 必须按区间反复聚合，
# 两者均会随数据量增长退化为全表扫描。v5 重建了 job_queues，因此创建索引前必须确认目标列依然存在。
CORE_INDEXES = (
    ("job_queues", ("target_client", "status"), "idx_job_queues_client_status"),
    ("analytics_data", ("timestamp",), "idx_analytics_data_timestamp"),
)


async def upgrade(ctx: MigrationContext) -> None:
    """
    执行 v3 的核心变更。

    模块表的列重命名由各模块包自己的 revision 完成，core 不记录模块表名。

    :param ctx: 迁移上下文。
    """
    await _rename_tables(ctx)
    await _rename_columns(ctx)
    await backfill_union_binds()
    await _ensure_channel_ids(ctx)
    await _drop_legacy_bots_id()
    await _add_union_record_columns(ctx)
    await _create_indexes(ctx)


async def _rename_tables(ctx: MigrationContext) -> None:
    # 核心表改用 union 命名。
    for old_table, new_table in CORE_RENAME_TABLES.items():
        if not await ctx.has_table(old_table):
            continue
        if await ctx.has_table(new_table):
            rows = await ctx.fetch_all(f"SELECT COUNT(*) AS cnt FROM {ctx.quote(new_table)};")
            if rows and rows[0]["cnt"]:
                continue
            await ctx.execute(f"DROP TABLE {ctx.quote(new_table)};")
        await ctx.rename_table(old_table, new_table)


async def _rename_columns(ctx: MigrationContext) -> None:
    # 将核心表的主键列重命名为 union_id。
    for old_column, tables in CORE_RENAME_COLUMNS.items():
        for table in tables:
            if not await ctx.has_column(table, old_column):
                continue
            await ctx.rename_column(table, old_column, "union_id", "VARCHAR(512) NOT NULL")


async def _ensure_channel_ids(ctx: MigrationContext) -> None:
    # 为绑定行补充消息通道编号并按组顺延。
    # 通道编号必须在组内逐个顺延，若一律保留默认值，同一 union 下的全部场景会被判定为同一条消息
    # 通道，命令与推送将相互去重，导致场景不再有消息送达。
    if not await ctx.has_column("target_union_bind", "channel_id"):
        await ctx.add_column("target_union_bind", "channel_id", "INT", null=False, default="1")
    for union_id in set(await TargetUnionBind.all().values_list("union_id", flat=True)):
        binds = await TargetUnionBind.filter(union_id=union_id).order_by("bound_at")
        for channel_id, bind in enumerate(binds, start=1):
            bind.channel_id = channel_id
            # 后续 revision 追加的列当前尚不存在，执行整行保存会因缺少列被判定为部分修改状态。
            await bind.save(update_fields=["channel_id"])


async def _drop_legacy_bots_id() -> None:
    # 旧版 connect 将互认记录保存为扁平列表，无法反向查询某条记录属于哪个场景，解绑时无法定位删除。
    # 该结构已调整为两级字典，清除旧值后重新执行一次 ``bind auto`` 即可。
    for target in await TargetUnionInfo.all():
        if isinstance(target.target_data.get("bots_id"), list):
            target.target_data.pop("bots_id")
            await target.save()


async def _add_union_record_columns(ctx: MigrationContext) -> None:
    # 为统计与审计表增设 union 列并回填。
    for table in UNION_RECORD_TABLES:
        for column, source in (("target_union_id", "target_id"), ("sender_union_id", "sender_id")):
            if await ctx.has_column(table, column):
                continue
            await ctx.add_column(table, column, "VARCHAR(512)")
            await ctx.execute(
                f"UPDATE {ctx.quote(table)} SET {ctx.quote(column)} = {ctx.quote(source)} "
                f"WHERE {ctx.quote(column)} IS NULL;"
            )


async def _create_indexes(ctx: MigrationContext) -> None:
    # 为轮询与区间统计补充创建索引。
    for table, columns, index_name in CORE_INDEXES:
        if not await ctx.has_column(table, columns[0]):
            continue
        if await ctx.has_index(table, columns[0]):
            continue
        await ctx.create_index(table, list(columns), index_name)
