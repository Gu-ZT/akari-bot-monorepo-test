"""数据库升级的兼容入口。

v1 至 v6 的升级逻辑与旧版本号转换由 :mod:`akaribot.core.database.legacy` 实现，按包注册的迁移记录（revision）
由 :mod:`akaribot.core.database.migration` 执行。该模块仅保留既有的 ``from akaribot.core.database.update
import update_database`` 导入入口。
"""

from akaribot.core.database.legacy import update_database

__all__ = ["update_database"]
