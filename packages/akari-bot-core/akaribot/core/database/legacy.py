"""数据库升级的旧路径与版本号转换。

v1→v6 的升级步骤已通过生产环境验证，该模块原样保留这套逻辑。用新代码重新推导
历史结构的风险高于直接沿用，因此不拆分为 revision 重新执行。

新建数据库与已记录版本的数据库使用 :mod:`core.database.migration` 的按包 revision。
既有旧数据库先由该模块升级至 v6，再将结果记录至 ``schema_migrations``，之后不再进入该模块。

模块表结构在此仍有记录，这是兼容实现的必要代价。既有旧数据库的升级必须先于版本记录完成，而模块包可能
未安装。该兼容实现至少保留 2 个大版本周期，之后连同 :data:`LEGACY_MAP` 一并删除。
"""

from tortoise import Tortoise

from akaribot.core.database import fetch_module_db
from akaribot.core.database.link import db_type, get_db_link
from akaribot.core.database.models import (
    DBVersion,
    SchemaMigration,
    TargetUnionInfo,
    TargetUnionBind,
    backfill_union_binds,
)
from akaribot.core.logger import Logger
from akaribot.core.utils.url_audit import GlobalURLAllowlist, GlobalURLBlocklist

# 旧版本号的终点。到达该版本后旧数据库不再需要逐级升级，仅需记录 revision。
LATEST_LEGACY_VERSION = 6

# 旧版本号到 (包名, revision) 的对照表。使用包名以与 PackageRegistry.migration_dirs()
# 的键保持一致。旧数据库升级至指定版本后，该版本及之前的所有 revision 均标记为已应用，避免重复执行。
LEGACY_MAP: dict[int, list[tuple[str, str]]] = {
    1: [("core", "0001_initial")],
    2: [("core", "0002_banned_users_and_nullable_sender")],
    3: [
        ("core", "0003_union_core"),
        ("akari-bot-module-cytoid", "0002_union_id"),
        ("akari-bot-module-maimai", "0002_union_id"),
        ("akari-bot-module-phigros", "0002_union_id"),
        ("akari-bot-module-wiki", "0002_union_id"),
    ],
    4: [("akari-bot-module-wiki", "0003_url_rules_to_global")],
    5: [("core", "0005_rebuild_job_queues")],
    6: [("akari-bot-module-maimai", "0003_oauth_columns")],
}

# 升级至 v3 时，以平台 ID 为主键的 2 张核心表调整为关联 Union，表名与模型名称保持一致，
# 以免“target_info”等历史名称引起混淆。
UNION_RENAME_CORE_TABLES = {
    "sender_info": "sender_union_info",
    "target_info": "target_union_info",
}

# 升级至 v3 时，以平台 ID 为主键的表调整为关联 Union。历史数据的 Union ID 直接沿用原 ID，因此仅需要重命名主键列。
UNION_RENAME_TABLES = {
    "sender_id": [
        "sender_union_info",
        "module_cytoid_bind_info",
        "module_maimai_diving_prober_bind_info",
        "module_maimai_lxns_prober_bind_info",
        "module_phigros_bind_info",
    ],
    "target_id": [
        "target_union_info",
        "module_wiki_target_set_info",
        "module_wikilog_target_set_info",
    ],
}

# v3 中，统计与审计表保留原始 ID，额外新增 Union 列用于聚合。
UNION_RECORD_TABLES = ["analytics_data", "unfriendly_actions"]

# v4 中，Wiki API 独立名单并入全局 URL 规则文件，迁移成功后移除原有数据表。
WIKI_URL_RULE_TABLES = (
    ("module_wiki_allow_list", GlobalURLAllowlist),
    ("module_wiki_block_list", GlobalURLBlocklist),
)

# v6 中，绑定表补充 OAuth 授权所需的列，水鱼与落雪 2 个平台的数据获取方式均通过 OAuth 令牌完成。
OAUTH_BIND_COLUMNS = (
    ("module_maimai_diving_prober_bind_info", "refresh_token", "VARCHAR(1024)"),
    ("module_maimai_diving_prober_bind_info", "subject", "VARCHAR(512)"),
    ("module_maimai_lxns_prober_bind_info", "refresh_token", "VARCHAR(1024)"),
)

# v6 中不再读写的历史列。落雪绑定采用上传 OAuth 令牌方式，模型不再声明好友码列。
# 保留该列会导致数据库结构与模型长期不一致（旧列带 NOT NULL 且无默认值，新写入会直接失败）。
OBSOLETE_BIND_COLUMNS = (("module_maimai_lxns_prober_bind_info", "friend_code"),)


def quote_ident(name: str) -> str:
    return f'"{name}"' if db_type == "sqlite" else f"`{name}`"


async def has_table(conn, table: str) -> bool:
    if db_type == "sqlite":
        rows = await conn.execute_query_dict(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?;", [table]
        )
    else:
        rows = await conn.execute_query_dict(
            "SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s;",
            [table],
        )
    return bool(rows)


async def has_column(conn, table: str, column: str) -> bool:
    if db_type == "sqlite":
        rows = await conn.execute_query_dict(f"PRAGMA table_info({quote_ident(table)});")
        return any(row["name"] == column for row in rows)
    rows = await conn.execute_query_dict(
        "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s;",
        [table, column],
    )
    return bool(rows)


async def has_index(conn, table: str, column: str) -> bool:
    if db_type == "sqlite":
        indexes = await conn.execute_query_dict(f"PRAGMA index_list({quote_ident(table)});")
        for index in indexes:
            columns = await conn.execute_query_dict(f"PRAGMA index_info({quote_ident(index['name'])});")
            if columns and columns[0]["name"] == column:
                return True
        return False
    rows = await conn.execute_query_dict(
        "SELECT INDEX_NAME FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s AND SEQ_IN_INDEX = 1;",
        [table, column],
    )
    return bool(rows)


async def migrate_wiki_url_rules(conn) -> None:
    for table, rule_list in WIKI_URL_RULE_TABLES:
        if not await has_table(conn, table):
            continue
        rows = await conn.execute_query_dict(f"SELECT {quote_ident('api_link')} FROM {quote_ident(table)};")
        rule_list.import_user_rules(row["api_link"] for row in rows)
        await conn.execute_query(f"DROP TABLE {quote_ident(table)};")


async def update_database_to_v3(conn):
    """将数据库升级至 v3，使业务数据独立于具体平台 ID，统一关联至 Union。

    :param conn: 数据库连接。
    """
    # 核心表重命名。调用方已预先创建数据表，空目标表需要先删除再重命名以免冲突。
    # 目标表若已包含数据，说明重命名已完成，直接跳过即可。
    for old_table, new_table in UNION_RENAME_CORE_TABLES.items():
        if not await has_table(conn, old_table):
            continue
        if await has_table(conn, new_table):
            rows = await conn.execute_query_dict(f"SELECT COUNT(*) AS cnt FROM {quote_ident(new_table)};")
            if rows and rows[0]["cnt"]:
                continue
            await conn.execute_query(f"DROP TABLE {quote_ident(new_table)};")
        await conn.execute_query(f"ALTER TABLE {quote_ident(old_table)} RENAME TO {quote_ident(new_table)};")

    # 主键列重命名操作。表由 generate_schemas() 新建时已使用 union_id，此时旧列不存在，直接跳过即可。
    for old_column, tables in UNION_RENAME_TABLES.items():
        for table in tables:
            if not await has_column(conn, table, old_column):
                continue
            if db_type == "sqlite":
                await conn.execute_query(
                    f"ALTER TABLE {quote_ident(table)} RENAME COLUMN {quote_ident(old_column)} TO 'union_id';"
                )
            else:
                # CHANGE COLUMN 兼容 MySQL 8.0 以下版本。
                await conn.execute_query(
                    f"ALTER TABLE {quote_ident(table)} CHANGE COLUMN {quote_ident(old_column)} {quote_ident('union_id')} VARCHAR(512) NOT NULL;"
                )

    # 补充创建映射记录。历史数据的 Union ID 与原始 ID 一致，按原值对应写入即可。
    # 账号级封禁保持关闭状态，原封禁状态已记录于 Union 中。
    await backfill_union_binds()

    # 消息通道编号维护。target_union_bind 由 generate_schemas() 新建时已包含该列，标准升级流程不执行该逻辑。
    if not await has_column(conn, "target_union_bind", "channel_id"):
        if db_type == "sqlite":
            await conn.execute_query('ALTER TABLE "target_union_bind" ADD COLUMN "channel_id" INT NOT NULL DEFAULT 1;')
        else:
            await conn.execute_query("ALTER TABLE `target_union_bind` ADD COLUMN `channel_id` INT NOT NULL DEFAULT 1;")

    # 通道编号必须在组内逐个顺延。若一律保留默认值 1，同一组下的全部场景会被判定为同一条消息通道，
    # 命令与推送将相互去重，导致场景无法收到消息。
    for union_id in set(await TargetUnionBind.all().values_list("union_id", flat=True)):
        binds = await TargetUnionBind.filter(union_id=union_id).order_by("bound_at")
        for channel_id, bind in enumerate(binds, start=1):
            bind.channel_id = channel_id
            await bind.save()

    # 旧版 connect 将机器人互认记录存为扁平列表，无法反向查询某条记录属于哪个场景，解绑时无法删除。
    # 该结构已调整为 2 级字典，清除旧值后重新执行一次 bind auto 即可。
    for target in await TargetUnionInfo.all():
        if isinstance(target.target_data.get("bots_id"), list):
            target.target_data.pop("bots_id")
            await target.save()

    # 统计与审计表新增列并回填，历史记录的原始 ID 保持不变。
    for table in UNION_RECORD_TABLES:
        for column, source in (("target_union_id", "target_id"), ("sender_union_id", "sender_id")):
            if await has_column(conn, table, column):
                continue
            if db_type == "sqlite":
                await conn.execute_query(
                    f"ALTER TABLE {quote_ident(table)} ADD COLUMN {quote_ident(column)} VARCHAR(512) NULL;"
                )
            else:
                await conn.execute_query(
                    f"ALTER TABLE {quote_ident(table)} ADD COLUMN {quote_ident(column)} VARCHAR(512) NULL;"
                )
            await conn.execute_query(
                f"UPDATE {quote_ident(table)} SET {quote_ident(column)} = {quote_ident(source)} WHERE {quote_ident(column)} IS NULL;"
            )

    # 为轮询与区间统计创建索引。job_queues 每 100 ms 轮询一次，analytics_data 需要按区间聚合，
    # 缺少索引会随行数增长转为全表扫描。开发阶段已升至 v3 的数据库可将版本号退回 2 后重新执行以补充创建索引。
    for table, column, index_name in (
        ("job_queues", "target_client", "idx_job_queues_client_status"),
        ("analytics_data", "timestamp", "idx_analytics_data_timestamp"),
    ):
        if await has_index(conn, table, column):
            continue
        if db_type == "sqlite":
            columns = (
                f"{quote_ident('target_client')}, {quote_ident('status')}"
                if table == "job_queues"
                else quote_ident(column)
            )
            await conn.execute_query(f"CREATE INDEX {quote_ident(index_name)} ON {quote_ident(table)} ({columns});")
        else:
            columns = (
                f"{quote_ident('target_client')}, {quote_ident('status')}"
                if table == "job_queues"
                else quote_ident(column)
            )
            await conn.execute_query(f"CREATE INDEX {quote_ident(index_name)} ON {quote_ident(table)} ({columns});")

    if not await has_column(conn, "module_phigros_bind_info", "is_international"):
        if db_type == "sqlite":
            await conn.execute_query(
                f"ALTER TABLE {quote_ident('module_phigros_bind_info')} ADD COLUMN {quote_ident('is_international')} INT NOT NULL DEFAULT 0;"
            )
        else:
            await conn.execute_query(
                f"ALTER TABLE {quote_ident('module_phigros_bind_info')} ADD COLUMN {quote_ident('is_international')} BOOL NOT NULL DEFAULT 0;"
            )


async def update_database_to_v4(conn):
    """将数据库升级至 v4，将 Wiki API 名单迁入全局 URL 名单。

    :param conn: 数据库连接。
    """
    await migrate_wiki_url_rules(conn)


async def update_database_to_v5(conn):
    """将数据库升级至 v5，丢弃原有任务队列表并按当前模型重新创建。

    :param conn: 数据库连接。
    """
    await conn.execute_query(f"DROP TABLE IF EXISTS {quote_ident('job_queues')};")
    await Tortoise.generate_schemas(safe=True)


async def update_database_to_v6(conn):
    """将数据库升级至 v6，为绑定表调整 OAuth 授权所需的列。

    水鱼的应用属于公开客户端，令牌交换接口不可用，仅能逐用户保存 refresh token。落雪平台直接保存授权令牌。
    由 ``generate_schemas()`` 新建的表已有这些列，跳过即可。历史记录缺少 refresh token，在用户重新
    绑定前不可用。

    同时删除落雪的原有好友码列。该字段已移出模型，但原有数据表仍带有 NOT NULL 且无默认值约束，保留该列会导致新绑定
    直接写入失败。2 段变更均先检查再执行，可重复运行。

    :param conn: 数据库连接。
    """
    for table, column, column_type in OAUTH_BIND_COLUMNS:
        if not await has_table(conn, table):
            # 未启用该模块时该表可能不存在，此时无需迁移。
            continue
        if await has_column(conn, table, column):
            continue
        await conn.execute_query(
            f"ALTER TABLE {quote_ident(table)} ADD COLUMN {quote_ident(column)} {column_type} NULL;"
        )
    for table, column in OBSOLETE_BIND_COLUMNS:
        if not await has_table(conn, table):
            continue
        if not await has_column(conn, table, column):
            continue
        await conn.execute_query(f"ALTER TABLE {quote_ident(table)} DROP COLUMN {quote_ident(column)};")


async def drop_indexes_on_missing_columns(conn) -> None:
    """删除指向不存在列的索引。

    ``generate_schemas(safe=True)`` 会为已存在的数据表补充创建按当前模型声明的索引，
    而原有数据表可能尚未修改列名，于是出现指向不存在列的索引。

    SQLite 修改任何表结构时均会重新解析整个数据库结构，这类索引会导致升级的首条 ALTER 失败。
    删除的索引随后由 ``generate_schemas`` 按模型重建。

    :param conn: 数据库连接。
    """
    if db_type != "sqlite":
        return
    indexes = await conn.execute_query_dict("SELECT name FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL;")
    for index in indexes:
        columns = await conn.execute_query_dict(f"PRAGMA index_info({quote_ident(index['name'])});")
        if any(column["name"] is None for column in columns):
            Logger.warning(f"Dropping index {index['name']} which references missing columns.")
            await conn.execute_query(f"DROP INDEX IF EXISTS {quote_ident(index['name'])};")


async def update_database_to_v7(conn):
    """为场景绑定表补充主动推送优先级列。列已存在时跳过。

    :param conn: 数据库连接。
    """
    if await has_column(conn, "target_union_bind", "push_priority"):
        return
    await conn.execute_query(
        f"ALTER TABLE {quote_ident('target_union_bind')} "
        f"ADD COLUMN {quote_ident('push_priority')} INT NOT NULL DEFAULT 0;"
    )


async def update_database_to_v8(conn):
    """为验证码验证记录表补充提醒阶段列。表或列已处理时跳过。

    :param conn: 数据库连接。
    """
    table = "module_captcha_challenge"
    if not await has_table(conn, table):
        # 未启用验证码模块时该表可能不存在，此时无需迁移。
        return
    if await has_column(conn, table, "reminder_stage"):
        return
    await conn.execute_query(
        f"ALTER TABLE {quote_ident(table)} ADD COLUMN {quote_ident('reminder_stage')} INT NOT NULL DEFAULT 0;"
    )


async def legacy_upgrade_to_v6(conn=None) -> int | None:
    """按旧版本号将既有数据库逐级升级至 v6，返回升级前的版本号。

    调用方必须已完成数据库初始化。该函数直接复用 ``init_db()`` 的现有连接，保持连接生命周期
    由调用方管理。每一步先检查再执行，中断后重新运行具备幂等性。

    :param conn: 数据库连接，省略时使用默认连接。
    :return: 升级前的版本号，无版本记录时为 ``None``。
    """
    conn = conn if conn is not None else Tortoise.get_connection("default")
    await drop_indexes_on_missing_columns(conn)
    query_dbver = await DBVersion.first()
    if query_dbver:
        db_version = query_dbver.version
        if db_version < 2:
            query_dbver = await DBVersion.first()

            if db_type == "sqlite":
                await conn.execute_script("""
                    PRAGMA foreign_keys=off;

                    CREATE TABLE _new_target_info (
                        target_id VARCHAR(512) PRIMARY KEY,
                        blocked BOOLEAN NOT NULL,
                        muted BOOLEAN NOT NULL,
                        locale VARCHAR(32) NOT NULL,
                        modules JSON NOT NULL DEFAULT '[]',
                        custom_admins JSON NOT NULL DEFAULT '[]',
                        banned_users JSON NOT NULL DEFAULT '[]',
                        target_data JSON NOT NULL DEFAULT '{}'
                    );

                    INSERT INTO _new_target_info (target_id, blocked, muted, locale, modules, custom_admins, banned_users, target_data)
                    SELECT target_id, blocked, muted, locale, modules, custom_admins, '[]', target_data FROM target_info;

                    DROP TABLE target_info;
                    ALTER TABLE _new_target_info RENAME TO target_info;

                    CREATE TABLE _new_analytics_data (
                        id INTEGER PRIMARY KEY,
                        module_name VARCHAR(512) NOT NULL,
                        module_type VARCHAR(512) NOT NULL,
                        target_id VARCHAR(512) NOT NULL,
                        sender_id VARCHAR(512),
                        command TEXT,
                        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                    );

                    INSERT INTO _new_analytics_data (id, module_name, module_type, target_id, sender_id, command, timestamp)
                    SELECT id, module_name, module_type, target_id, sender_id, command, timestamp FROM analytics_data;

                    DROP TABLE analytics_data;
                    ALTER TABLE _new_analytics_data RENAME TO analytics_data;

                    PRAGMA foreign_keys=on;
                """)
            else:
                await conn.execute_query("""
                                         ALTER TABLE target_info
                                             ADD COLUMN banned_users JSON DEFAULT NULL AFTER custom_admins;

                                         UPDATE target_info
                                         SET banned_users =
                                                 IF(
                                                     JSON_CONTAINS_PATH(target_data, 'one', '$.ban'),
                                                     JSON_EXTRACT(target_data, '$.ban'),
                                                     JSON_ARRAY()
                                                 ),
                                             target_data  = JSON_REMOVE(target_data, '$.ban');

                                         ALTER TABLE analytics_data
                                             MODIFY sender_id VARCHAR(512) NULL;

                                         """)

            await query_dbver.delete()
            await DBVersion.create(version=2)
        if db_version < 3:
            query_dbver = await DBVersion.first()

            await update_database_to_v3(conn)

            await query_dbver.delete()
            await DBVersion.create(version=3)
        if db_version < 4:
            query_dbver = await DBVersion.first()

            await update_database_to_v4(conn)

            await query_dbver.delete()
            await DBVersion.create(version=4)
        if db_version < 5:
            query_dbver = await DBVersion.first()

            await update_database_to_v5(conn)

            await query_dbver.delete()
            await DBVersion.create(version=5)
        if db_version < 6:
            query_dbver = await DBVersion.first()

            await update_database_to_v6(conn)

            await query_dbver.delete()
            await DBVersion.create(version=6)
        return db_version
    return None


async def update_database():
    """既有兼容入口，自行建立连接并将已有数据库升级至 v6。

    仅为既有的 ``core.database.update.update_database`` 导入点保留，当前标准升级流程由
    :func:`core.database.migration.run_startup_migrations` 统一触发。
    """
    database_list = fetch_module_db()
    await Tortoise.init(db_url=get_db_link(), modules={"models": ["akaribot.core.database.models"] + database_list})

    await Tortoise.generate_schemas(safe=True)

    await legacy_upgrade_to_v6()
    await Tortoise.close_connections()


async def convert_legacy_version() -> int | None:
    """将旧版本号转换为 ``schema_migrations`` 记录。

    仅在 ``schema_migrations`` 为空且 ``database_version`` 存在记录时执行一次。
    前者为空说明该数据库尚未记录过 revision，后者存在记录说明数据库来自旧版本。

    版本低于 v6 时先按旧逻辑升级至 v6，再将不超过该版本的 revision 全部记录为已应用，
    避免重复执行已验证的升级步骤。

    :return: 转换前的旧版本号，已为新格式时返回 ``None``。
    """
    if await SchemaMigration.all().exists():
        return None
    row = await DBVersion.first()
    if row is None:
        return None

    version = row.version
    if version < LATEST_LEGACY_VERSION:
        Logger.info(f"Upgrading legacy database from v{version} to v{LATEST_LEGACY_VERSION}.")
        await legacy_upgrade_to_v6()

    from akaribot.core.database.migration import MigrationRunner

    revisions: dict[str, list[str]] = {}
    for legacy_version in sorted(LEGACY_MAP):
        if legacy_version > version:
            break
        for package, revision in LEGACY_MAP[legacy_version]:
            revisions.setdefault(package, []).append(revision)
    for package, package_revisions in revisions.items():
        await MigrationRunner.stamp(package, package_revisions)

    Logger.info(f"Converted legacy database version {version} to schema_migrations.")
    return version
