# OneBot 适配器

OneBot 适配器通过 OneBot 反向 WebSocket 接入 QQ，处理群聊、私信和通知事件。

## 平台概述

适配器在本地启动 WebSocket 服务，由 OneBot 协议端反向连接。消息按 CQ 码或消息段解析。

群聊目标前缀为 `QQ|Group`，私信目标前缀为 `QQ|Private`。两个前缀均归属于 `QQ` 客户端身份。

除消息外，适配器还处理戳一戳、群消息表情点赞、好友请求、群邀请，以及机器人被禁言和被移出群聊等通知。

## 安装

在实例目录内执行：

```sh
akaribot module add akari-bot-adapter-onebot
```

安装完成后由守护进程按配置启动。当 `bot_onebot.enable = true` 时启动服务。

## 配置

配置表为 `bot_onebot`，密钥表为 `bot_onebot_secret`。两张表均保存在 `config/bot_onebot.toml` 中。

需要多个机器人账号时，可使用 `akaribot adapter instance add onebot <实例 ID>` 新增实例。实例表名为 `bot_onebot-<实例 ID>`，密钥表名为 `bot_onebot-<实例 ID>_secret`。两张表均保存在 `config/bot_onebot-<实例 ID>.toml` 中。

主要字段如下，完整字段与默认值参见 [config.md](config.md)。

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `enable` | bool | `false` | 是否启动 OneBot 服务。 |
| `qq_host` | str | `127.0.0.1:8080` | 反向 WebSocket 监听地址，格式为 `host:port`。 |
| `qq_access_token` | str | `""` | 连接鉴权令牌，位于密钥表。 |
| `qq_enable_temp_session` | bool | `true` | 是否处理临时会话。 |
| `qq_enable_listening_self_message` | bool | `false` | 是否监听机器人自身消息。 |

## 必填信息

- `qq_access_token`：协议端设置的访问令牌。协议端未启用鉴权时留空。

## 监听地址与端口

- 适配器默认监听 `127.0.0.1:8080`，可以通过 `qq_host` 配置为其他 `host:port`。
- OneBot 协议端需要使用反向 WebSocket 连接，可用路径为 `/ws`、`/ws/event` 与 `/ws/api`。
- 服务启动超时时间为 120 秒。

## 平台能力

| 能力 | 状态 | 说明 |
| --- | --- | --- |
| 图片、音频、视频 | 支持 | — |
| Markdown | 不支持 | 消息按纯文本发送。 |
| 按钮与动作文本 | 不支持 | — |
| 表情回应 | 支持 | 通过群消息表情点赞实现。 |
| 引用回复 | 支持 | — |
| 输入状态 | 支持 | 通过添加回应表情表示正在处理。 |
| 消息撤回 | 支持 | 群聊与私信均可撤回。 |
| 群组管理 | 支持 | 包含禁言、踢出与管理员设置。 |
| 权限组 | 支持 | — |
| 消息节点 | 支持 | 合并转发按消息节点处理。 |
| 私信 | 支持 | — |
| RSS 推送 | 支持 | — |

链接管理与内容审核分别由 core 配置 `config.enable_urlmanager` 与 `config.enable_dirty_check` 控制。

## 私信与群聊

- 群聊的目标前缀为 `QQ|Group`，私信的目标前缀为 `QQ|Private`。
- 临时会话由 `qq_enable_temp_session` 控制。
- 群聊是否必须 @机器人由 core 的 `mention_required` 控制。
- 机器人默认不处理自身发送的消息。启用 `qq_enable_listening_self_message` 后，自身消息也会处理。
- 启用 core 的 `config.quick_confirm` 时，戳一戳会触发确认命令。
- 好友请求和群邀请默认仅自动同意超级管理员和白名单用户发来的请求。
- 其他用户发来的请求是否自动同意，分别由 `qq_allow_approve_friend` 与 `qq_allow_approve_group_invite` 控制。
- 启用 core 的 `config.enable_tos` 后，机器人被禁言或被移出群聊将记入违规记录，相关场景亦会被执行封禁。

## 外部依赖

- 兼容 OneBot 的协议端，并配置为反向 WebSocket。
- 出站连接遵循 core 的 `secret.proxy` 与 `config.proxy_disable_ssl` 设置。
