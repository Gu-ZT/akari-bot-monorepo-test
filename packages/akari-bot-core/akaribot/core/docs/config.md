# 配置

AkariBot 的配置系统围绕 3 条原则设计，成员包目录约定参见[模块开发](module-development.md)与[适配器开发](adapter-development.md)：

- **2 层合并**：`config/global/` 存放只读的全局默认值，`config/` 存放当前实例的覆盖项。用户配置仅填写需要修改的字段，其余键自动沿用全局默认值。
- **模板即规则**：模块与适配器通过配置模板类声明字段名称、类型与默认值，业务代码直接读取类属性即可。
- **运行阶段只读**：为避免多进程并发写入损坏文件，实例启动后的平台进程与 Server 均处于只读模式。

## 声明与读取配置

### 声明配置模板

在所属成员包的 `config.py` 中用装饰器声明模板类：

| 装饰器 | 对应配置表 | 使用方 |
| --- | --- | --- |
| `@on_base_config()` | 配置表之外的顶层键 | `config.toml` 的 `default_locale`、`config_version` |
| `@on_config("config")` | `[config]` | 核心公开配置 |
| `@on_config("config", secret=True)` | `[secret]` | 核心密钥 |
| `@on_bot_config("telegram")` | `bot_telegram` | 适配器配置 |
| `@on_module_config("dice")` | `module_dice` | 模块配置 |

字段类型与默认值规则：

- 支持 `bool`、`datetime`、`date`、`float`、`int`、`list`、`str`，列表默认值写作 `[]`。
- 未提供默认值的必填项生成 `<Replace me with <type> value>` 占位符，读取时返回 `None`。
- 包含不受支持成员的联合类型（例如 `str | None`）生成通用占位符 `<Replace me>`。
- 键名统一转为小写后再读写。

### 读取配置值

业务代码直接读取模板类属性，访问未声明字段会抛出 `AttributeError`。

```python
from akaribot.core.api import CoreConfig

if CoreConfig.enable_analytics:
    ...
```

读取到的值为模板占位符时返回 `None`。值类型与模板声明不符时，框架记录警告并返回原始值。

需要底层读写能力时，可调用 `CFGManager`：

| 方法 | 说明 |
| --- | --- |
| `CFGManager.get(q, default=None, cfg_type=None, secret=False, table_name=None)` | 读取配置值，缺失时写入默认值 |
| `CFGManager.has(q, secret=False, table_name=None)` | 检查配置键是否存在 |
| `CFGManager.write(...)` | 写入配置（受只读模式限制） |
| `CFGManager.edit_write(...)`、`edit_delete(...)` | 交互式编辑写入与删除（需要获得明确授权） |
| `CFGManager.save()` | 仅保存内容发生变动的配置文件 |

### 补充字段注释

在模板类中声明字段后，必须在所属成员包的 `locales/zh_cn.json` 中补齐注释，键名为 `config.comments.<表名>.<字段名>`：

- 核心公开表为 `config`，核心密钥表为 `secret`。
- 适配器表为 `bot_<平台>`，密钥表为 `bot_<平台>_secret`。
- 模块表为 `module_<模块>`，密钥表为 `module_<模块>_secret`。

生成配置文件时注释会一并写入。切换 `default_locale` 后，`CFGManager.repair_i18n_comments()` 会按新语言重写注释。

## 文件布局与全局默认层

### 文件与表布局

公开配置与密钥配置放在同一文件中，通过 `_secret` 表名后缀区分：

| 文件 | 配置表 | 用途 |
| --- | --- | --- |
| `config.toml` | `[config]`、`[secret]` 及顶层 `default_locale`、`config_version` | 核心配置与核心密钥 |
| `jobqueue.toml` | `[jobqueue]`、`[jobqueue_secret]` | 通信后端与 Hub 令牌 |
| `s3.toml` | `[s3]`、`[s3_secret]` | 对象存储 |
| `smtp.toml` | `[smtp]`、`[smtp_secret]` | 邮件上报 |
| `webrender.toml` | `[webrender]` | 网页渲染 |
| `bot_<平台>.toml` | `[bot_<平台>]`、`[bot_<平台>_secret]` | 适配器配置 |
| `module_<模块>.toml` | `[module_<模块>]`、`[module_<模块>_secret]` | 模块配置 |

### 全局默认层与覆盖

`config/global/` 存放只读的默认配置文件（`<表名>.global.toml` 或 `<表名>.global.json`）。加载时，`CFGManager` 先读取全局层，再与用户层 `config/<表名>.toml` 递归合并：

```toml
# config/global/config.global.toml
[config]
command_prefix = ["~"]

# config/config.toml
[config]
command_prefix = ["!"]  # 仅覆盖这一项，其余键沿用全局值
```

- 用户层优先覆盖同名的标量、列表与子表。写入、删除与注释修复仅作用于用户层，`config/global/` 始终只读。
- 删除用户层中的某个键后，该键自动回退至全局默认值。删除整个用户配置文件后，所有配置项均使用全局默认层。
- 多实例部署下，适配器实例表（例如 `bot_telegram-alt`）缺失的键会回退至平台基础配置表，写入仅作用于对应实例表。

## 只读约束与配置迁移

### 只读约束与文件锁

- 守护进程启动子进程前设置 `AKARI_CONFIG_READONLY=1`，平台进程与 Server 仅可读取配置。缺失项仅在初始化前阶段（`pre-init`）自动补充。
- 在只读进程中调用 `write()` 或 `save()` 会抛出 `ConfigOperationError`。`edit_write()` 与 `edit_delete()` 仅限 <CommandInline command="config" /> 命令与启动密钥初始化等明确授权场景调用。
- 写入前必须获取文件锁 `config/.config.lock`（最长等待 10 秒，超过 60 秒未更新视为过期），通过写入临时文件并调用 `os.replace` 完成原子替换。
- 文件修改时间变化后最多延迟 1 秒重新加载。磁盘文件被清空而内存缓存仍有效时，框架保留内存中的当前值。

### 配置版本与迁移

- `config.toml` 的 `config_version` 由 `akaribot.core.config.update` 负责升级。
- 其他配置文件的迁移脚本放在所属包的 `config_migrations/` 目录，文件名以 4 位数字编号开头。
- 新生成的配置文件以 `manifest.toml` 的 `config_schema_version` 作为初始版本，首个迁移编号必须为该值加 1，后续依次递增。

## 相关文档

- 模块配置清单字段说明，参见[模块开发](module-development.md#完整包结构与清单)。
- 配置注释的维护方式，参见[本地化](i18n.md)。
- `pre-init` 在启动流程中的位置，参见[架构](architecture.md#进程与生命周期)。
