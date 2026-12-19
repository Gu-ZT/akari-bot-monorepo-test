"""将 Wiki API 名单并入全局 URL 名单。

将按 Wiki API 分表存放的名单并入全局 URL 用户规则文件，使同一域名仅保留 1 份配置来源。迁移成功后删除旧数据表。

导入失败时保留旧数据表中的数据。`import_user_rules` 遇到无效规则会抛出异常，此时数据仍保留在旧数据表中，下次启动时可以重试，避免中途失败导致配置丢失。
"""

from __future__ import annotations

from akaribot.core.api import MigrationContext, GlobalURLAllowlist, GlobalURLBlocklist

REVISION = "0003_url_rules_to_global"
DEPENDS_ON = "0002_union_id"

URL_RULE_TABLES = (
    ("module_wiki_allow_list", GlobalURLAllowlist),
    ("module_wiki_block_list", GlobalURLBlocklist),
)


async def upgrade(ctx: MigrationContext) -> None:
    """
    迁移历史名单并删除历史数据表。

    :param ctx: 迁移上下文。
    """
    for table, rule_list in URL_RULE_TABLES:
        if not await ctx.has_table(table):
            continue
        rows = await ctx.fetch_all(f"SELECT {ctx.quote('api_link')} FROM {ctx.quote(table)};")
        rule_list.import_user_rules(row["api_link"] for row in rows)
        await ctx.execute(f"DROP TABLE {ctx.quote(table)};")
