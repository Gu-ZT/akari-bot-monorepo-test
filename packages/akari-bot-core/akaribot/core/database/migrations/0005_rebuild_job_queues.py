"""重建任务队列表。

JobQueue 记录仅表示进程间处理中的瞬态任务，跨版本升级时可直接重建。

协议 v2 的表结构与旧协议不兼容。保留无法可靠解释的历史任务会导致误执行，
因此直接丢弃原有数据表并按当前模型重新创建。
"""

from __future__ import annotations

from akaribot.core.database.migration import MigrationContext

REVISION = "0005_rebuild_job_queues"
DEPENDS_ON = "0003_union_core"


async def upgrade(ctx: MigrationContext) -> None:
    """
    删除旧任务队列表并重新创建。

    ``DROP TABLE IF EXISTS`` 与 safe 模式创建数据表均可安全重复执行，无需前置检查。

    :param ctx: 迁移上下文。
    """
    await ctx.execute(f"DROP TABLE IF EXISTS {ctx.quote('job_queues')};")
    await ctx.generate_schemas()
