# 数据库

本文介绍 AkariBot 的业务模型定义、Union 跨平台实体、双连接布局、迁移脚本与热重载机制。阅读前建议先通过[模块开发](module-development.md)了解成员包清单结构。

数据库层采用以下 2 项核心设计：

- **业务数据与本机缓存分离**：需要长期保存的业务数据通过 `default` 连接写入主数据库，可随时重建的本机缓存通过 `local` 连接单独存储。
- **通过 Union 实体统一跨平台身份**：平台原生账号或场景 ID 可能变动，且同一用户可能跨平台绑定多个账号，因此业务数据统一关联至持久化 `union_id`。

## 在模块中定义数据模型

模块自有模型放在 `database/models.py` 中，继承 `akaribot.core.api.DBModel` 并在 `Meta.table` 声明表名。

示例：

```python
from tortoise import fields

from akaribot.core.api import DBModel


class MyModuleData(DBModel):
    union_id = fields.CharField(max_length=512, db_index=True)
    payload = fields.JSONField(default={})

    class Meta:
        table = "module_my_data"
```

说明：

- 继承 `DBModel` 后，可直接通过 `get_by_target_id()` 与 `get_by_sender_id()` 按会话或 Union 查询记录。
- 新增数据表必须在所属成员包 `manifest.toml` 的 `owned_tables` 中声明，以便清理数据时识别数据表所属的包。
- 框架启动时会自动收集各成员包中的 `DBModel` 并注册至 `models` 应用，<CommandInline command="database" /> 命令据此展示表结构。

## Union 实体与并发写入

所有业务数据统一关联至 4 张核心 Union 表：

| 表名 | 关键列 | 说明 |
| --- | --- | --- |
| `sender_union_info` | `union_id` | 保存用户数据，包括 `blocked`、`trusted`、`superuser`、`warns`、`petal` 与 `sender_data` |
| `sender_union_bind` | `sender_id` → `union_id` | 平台账号到用户 Union 的映射 |
| `target_union_info` | `union_id` | 保存场景数据，包括 `muted`、`locale`、`modules`、`custom_admins`、`banned_users` 与 `target_data` |
| `target_union_bind` | `target_id` → `union_id`、`channel_id` | 平台场景到场景 Union 的映射及消息通道编号 |

常用操作规则：

- **解析或创建**：调用 `resolve_union(id, create=True)` 获取所属 Union，记录不存在时自动创建。
- **安全更新 JSON 字段**：场景数据（`config_module()`、`switch_mute()`、`edit_target_data()`）与用户数据（`edit_sender_data()`）的内置方法均在事务内加行锁更新，避免并发覆盖。
- **同通道去重**：同一 Union 下共享 `channel_id` 的场景属于同一消息通道，主动推送按通道仅投递一次。
- **清理关联数据**：`delete_union()` 会先校验外部引用，再清理该 Union 作用域下的全部记录。

跨表写入同一 Union 时，必须先进入 `union_mutation()`，再在 `default` 事务中锁定 Union 行，且查询与写入必须共用同一 `connection`。

示例：

```python
from tortoise.transactions import in_transaction

from akaribot.core.api import SenderUnionInfo, union_mutation


async def bind(union_id: str, username: str) -> bool:
    async with union_mutation():
        async with in_transaction("default") as connection:
            current = await (
                SenderUnionInfo.filter(union_id=union_id)
                .using_db(connection)
                .select_for_update()
                .first()
            )
            if not current:
                return False
            await MyModuleData.update_or_create(
                union_id=union_id,
                defaults={"payload": {"username": username}},
                using_db=connection,
            )
            return True
```

## 双连接布局

`init_db()` 注册 2 个独立的 Tortoise 对象关系映射（ORM）连接：

| 连接 | 默认连接字符串 | 应用 | 用途 |
| --- | --- | --- | --- |
| `default` | `sqlite://database/save.db` | `models` | 核心模型与各成员包业务模型 |
| `local` | `sqlite://database/local.db` | `local_models` | 敏感词缓存、外部平台活动记录等本机缓存表 |

说明：

- `default` 连接字符串由 `CoreSecretConfig.db_path` 提供。SQLite 相对路径始终以实例根目录为基准解析，独立于进程当前目录。
- SQLite 连接默认设置 `busy_timeout=30000` 并启用预写日志（WAL）模式，降低并发启动时的锁等待冲突。

## 迁移与热重载

### 数据库迁移

成员包将迁移脚本存放于 `migrations/` 目录（或 `manifest.toml` 的 `migrations` 字段指定路径），每个脚本对应一条迁移记录（revision）。

示例：

```python
REVISION = "0003_union_core"
DEPENDS_ON = "0002_banned_users_and_nullable_sender"


async def upgrade(ctx):
    ...
```

说明：

- **版本与执行顺序**：`REVISION` 不可为空，`DEPENDS_ON` 仅能指向同包内的迁移记录（未声明时按字典序执行）。启动时固定先执行 `core` 的迁移，再按包名字典序执行各成员包迁移。
- **记录与校验**：已应用的迁移记录至 `schema_migrations` 数据表，按 `(package, revision)` 去重，并通过 `checksum` 校验脚本是否被篡改。
- **幂等性要求**：SQLite 将单条迁移与版本记录纳入同一事务，而 MySQL 的数据定义语句（DDL）会自动提交事务，因此脚本必须先检查数据表或列是否存在再执行变更。
- **运行边界**：迁移仅在具备写入权限的初始化前阶段（`pre-init`）进程中运行，平台进程与 Server 仅读写数据。

`upgrade(ctx)` 接收的 `MigrationContext` 会按当前数据库方言生成 SQL，常用方法分为 3 类：

| 类别 | 方法 | 用途 |
| --- | --- | --- |
| 检查结构 | `has_table()`、`has_column()`、`column_is_nullable()`、`has_index()` | 执行 DDL 前检查数据表、列、可空性与索引是否存在 |
| 修改结构 | `add_column()`、`drop_column()`、`rename_table()`、`rename_column()`、`create_index()`、`generate_schemas()` | 新增列、删除列、重命名数据表、重命名列、创建索引或补充创建缺失的数据表 |
| 执行 SQL | `quote()`、`execute()`、`execute_script()`、`fetch_all()` | 标识符转义与直接执行原生 SQL 查询或脚本 |

### 热重载

模块安装、卸载或执行数据库维护时，框架按以下顺序切换连接：

1. `prepare_db_reload()` 在旧连接仍可用时初始化新上下文。
2. 等待 JobQueue 处理完队列中的现有任务，并使 Scheduler 进入维护时段。
3. `activate_db_reload()` 原子替换全局上下文并关闭旧连接。
4. 若准备或切换失败，`close_prepared_db_reload()` 丢弃新上下文，保持原有连接可用。

进程退出时，`close_db()` 释放连接并清理 Tortoise 的全局与任务级上下文。

## 相关文档

- `owned_tables` 与 `migrations` 清单字段说明，参见[模块开发](module-development.md#完整包结构与清单)。
- `pre-init` 与维护时段调度机制，参见[架构](architecture.md#进程与生命周期)与 [JobQueue](queue.md)。
- 数据库相关导出符号清单，参见[公开 API](public-api.md)。
