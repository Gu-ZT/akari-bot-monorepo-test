# 适配器开发

本文介绍平台适配器的包结构、能力声明、`ContextManager` 实现、入口注册与多实例配置。阅读前建议先通过[架构](architecture.md)了解平台进程与 Server 之间的消息收发流程。

适配器负责连接第三方聊天平台与 `core`。

入站时，适配器将平台 SDK 收到的消息转换为 `SessionInfo` 并提交给 Server。出站时，适配器将 Server 传递的消息与管理操作交由平台 SDK 执行。

开发新适配器按以下 4 步推进：

1. 创建包结构与 `info.py`，声明平台标识、ID 前缀与 `akaribot.adapters` 入口点。
2. 在 `features.py` 中声明平台能力，并按需返回机器人权限快照 `BotState`。
3. 在 `context.py` 中继承 `ContextManager`，实现收发、撤回与管理操作。
4. 在 `bot.py` 中注册上下文管理器、初始化客户端，并将平台事件交由 `Bot.process_message()` 处理。

## 包结构与平台身份

标准适配器包的目录结构如下：

```text
akari-bot-adapter-<平台>/
  pyproject.toml
  akaribot/adapters/<平台>/
    info.py         平台名称与 ID 前缀
    features.py     平台能力声明
    config.py       @on_bot_config 配置模板
    context.py      ContextManager 实现
    bot.py          平台入口与事件绑定
    manifest.toml   包清单与登录字段声明
```

在 `pyproject.toml` 中通过入口点注册平台键，目录名与平台键保持一致。

示例：

```toml
[project.entry-points."akaribot.adapters"]
telegram = "akaribot.adapters.telegram"
```

在 `manifest.toml` 中声明配置表与登录信息字段，供守护进程在启动前执行多实例冲突检查：

- `config_table = "bot_telegram"`：指向 `config.py` 中声明的配置表。
- `credential_fields = ["telegram_token"]`：列出用于检查重复的登录信息字段。

在 `info.py` 中声明平台名称与会话 ID 前缀。

示例：

```python
from akaribot.core.constants import Info

platform_name = "Telegram"
client_name = Info.resolve_client_name(platform_name)

sender_prefix = f"{client_name}|User"
sender_prefix_list = [sender_prefix]

target_prefix = client_name
target_prefix_list = [f"{client_name}|Private", f"{client_name}|Group"]
```

说明：

- `platform_name` 为平台展示名称，`client_name` 在多实例部署时附带实例后缀（例如 `Telegram-alt`）。
- 2 个前缀列表传入 `client_init()`，用于校验会话 ID 与建立平台路由映射。
- 守护进程在导入适配器前设置 `instance_id`，当 `bot_<平台>.toml` 中 `enable = true` 时启动该实例。

## 声明平台能力

在 `features.py` 中创建 `Features` 实例，并在 `ContextManager` 中作为类属性引用。

示例：

```python
from akaribot.core.api.adapters import Features

features = Features(support_image=True, support_delete=True, support_private_msg=True)
```

常用能力字段按类别分组如下：

| 分组 | 字段 |
| --- | --- |
| 媒体与格式 | `support_image`、`support_audio`、`support_video`、`support_markdown`、`support_markdown_extension`、`support_markdown_toggle`、`support_embed`、`support_card` |
| 交互 | `support_mention`、`support_reaction`、`support_quote`、`support_typing`、`support_wait`、`support_action_text`、`support_button` |
| 管理 | `support_delete`、`support_manage`、`support_permission_group` |
| 消息范围与开关 | `read_all_messages`、`support_rss`、`support_private_msg`、`support_handle_message_nodes`、`require_enable_modules`、`require_check_dirty_words`、`use_url_md_format`、`use_url_manager`、`use_running_mention` |

各适配器当前声明的能力如下，新增适配器时可对照参考：

<AdapterCapabilities />

说明：

- **平台级能力判断**：`client_init()` 注册节点时会同步上报 `capabilities`，框架据此判断正则、事件（需要 `read_all_messages`）与 RSS（需要 `support_rss`）模块是否可用。
- **场景级权限判断**：`check_bot_state()` 返回当前场景的 `BotState` 快照，框架据此校验模块声明的 `required_bot_permissions`。

## 实现 `ContextManager`

`ContextManager` 通过类属性维护 `session_id` 到平台上下文的映射，并提供 3 组生命周期方法：

- `add_context()` / `del_context()`：记录与移除上下文。
- `activate_context()` / `deactivate_context()`：标记入站消息处理区间，区间内保持上下文存活。
- `hold_context()` / `release_context()`：跨消息保持上下文，支持多层嵌套。

适配器必须实现以下抽象方法：

| 方法 | 用途 |
| --- | --- |
| `check_native_permission()`、`check_bot_state()` | 查询平台原生管理员与机器人权限快照 |
| `send_message()`、`send_private_msg()` | 发送频道消息与私聊消息 |
| `delete_message()`、`restrict_member()`、`unrestrict_member()`、`kick_member()` | 撤回消息、禁止发言、解除禁止发言与移除成员 |
| `ban_member()`、`unban_member()`、`grant_permission_group()`、`revoke_permission_group()` | 封禁、解封与权限组管理 |
| `add_reaction()`、`remove_reaction()`、`error_signal()`、`start_typing()`、`end_typing()` | 表情回应、错误提示与输入状态 |

说明：

- `derive_private_session()` 为基类具体方法，按 `target_id` 与 `target_from` 生成私聊会话副本，供 `send_private_msg()` 直接调用。
- 跨进程方法由 `PlatformAPI` 包装，Server 根据 `SessionInfo` 路由至目标平台进程。平台专属扩展接口同样通过 `PlatformAPI` 声明并绑定。

## 绑定平台入口

在 `bot.py` 中注册客户端与上下文管理器，并将平台 SDK 的入站消息与事件转发给 `Bot`。

示例：

```python
from akaribot.core.api import Bot
from akaribot.core.api.adapters import client_cleanup, client_init

Bot.register_bot(client_name=client_name)
ctx_id = Bot.register_context_manager(TelegramContextManager)
Bot.register_context_manager(TelegramFetchedContextManager, fetch_session=True)


async def on_startup():
    await client_init(target_prefix_list, sender_prefix_list)


async def on_shutdown():
    await client_cleanup()
```

说明：

- **注册与初始化**：`Bot.register_bot()` 初始化 `PrivateData` 目录与 `Info.client_name`。`client_init()` 负责初始化数据库（可选 `load_module_db=True`）、连接语言快照并注册节点。退出时调用 `client_cleanup()` 释放资源。
- **上下文槽位**：`register_context_manager()` 返回 `ctx_slot`，构造 `SessionInfo` 时必须包含该值。设置 `fetch_session=True` 的管理器专用于主动获取会话。
- **消息入站**：收到平台消息时，适配器将场景、发送者、`message_id`、`reply_id`、`messages`、`ctx_slot` 与 `bot_id` 组装为 `SessionInfo`，再调用 `Bot.process_message(session, ctx)`。
- **事件入站**：非消息类的平台事件通过 `EventInfo.assign(...)` 构造，再调用 `Bot.process_event()` 投递。

## 进阶：多实例、配置与本地化

### 多实例部署

同一适配器支持并行启动多个实例。实例 ID 必须匹配 `[a-z0-9_]{1,24}`，对应配置表名为 `bot_<平台>-<实例ID>`（例如 `bot_telegram-alt`）。

- 指定实例 ID 时，`Info.resolve_client_name(platform_name)` 返回 `平台-实例ID`，`platform_name` 保持不变。
- 实例配置表控制该实例的启用状态与差异配置，缺失项自动回退至平台基础配置表。
- 启动前，守护进程按 `manifest.toml` 中的 `credential_fields` 检查同平台其他实例的登录信息与监听端口，发现冲突时拒绝启动。

### 配置与本地化

- 适配器配置通过 `@on_bot_config("<平台>")` 声明，公开表名为 `bot_<平台>`，密钥表名为 `bot_<平台>_secret`。
- 配置注释在语言文件中的键名为 `config.comments.bot_<平台>.<字段名>`（密钥表附带 `_secret` 后缀）。
- 面向用户的文案仅在适配器包的 `locales/zh_cn.json` 中维护。

## 相关文档

- 跨进程 RPC 与信号机制说明，参见 [JobQueue](queue.md)。
- 配置分层与只读约束，参见[配置](config.md)。
- 本地化文案与插值规则，参见[本地化](i18n.md)。
- 适配器专用导出接口，参见[公开 API](public-api.md#适配器接口)。
