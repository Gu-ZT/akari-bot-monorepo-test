"""为 maimai 绑定数据表补充 OAuth 相关列并移除 friend_code 列。

水鱼公开客户端不支持换取令牌接口，需要为每位用户保存 refresh token。落雪绑定数据表同样保存用户的授权令牌。
缺失 refresh token 的记录需要在用户重新绑定后补全。

同时删除落雪绑定数据表中的 friend_code 列。当前模型不包含该列，而该列在旧数据表中为 NOT NULL 且无默认值，保留该列会导致新绑定写入失败。
"""

from __future__ import annotations

from akaribot.core.api import MigrationContext

REVISION = "0003_oauth_columns"
DEPENDS_ON = "0002_union_id"

OAUTH_COLUMNS = (
    ("module_maimai_diving_prober_bind_info", "refresh_token", "VARCHAR(1024)"),
    ("module_maimai_diving_prober_bind_info", "subject", "VARCHAR(512)"),
    ("module_maimai_lxns_prober_bind_info", "refresh_token", "VARCHAR(1024)"),
)

OBSOLETE_COLUMNS = (("module_maimai_lxns_prober_bind_info", "friend_code"),)


async def upgrade(ctx: MigrationContext) -> None:
    """
    补充 OAuth 列并删除落雪绑定数据表中的 friend_code 列。

    :param ctx: 迁移上下文。
    """
    for table, column, column_type in OAUTH_COLUMNS:
        # 未启用该模块时该数据表可能不存在，此时无需迁移。
        if not await ctx.has_table(table):
            continue
        if await ctx.has_column(table, column):
            continue
        await ctx.add_column(table, column, column_type)
    for table, column in OBSOLETE_COLUMNS:
        if not await ctx.has_table(table):
            continue
        if not await ctx.has_column(table, column):
            continue
        await ctx.drop_column(table, column)
