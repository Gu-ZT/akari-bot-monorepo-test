# OneBot 适配器

OneBot 适配器通过 OneBot 反向 WebSocket 接入 QQ，处理群聊、私信和通知事件。

## 平台概述

适配器在本地启动 WebSocket 服务，由 OneBot 协议端反向连接。消息按 CQ 码或消息段解析。

群聊目标前缀为 `QQ|Group`，私信目标前缀为 `QQ|Private`。两个前缀同属 `QQ` 客户端身份。

除消息外，适配器还处理戳一戳、群消息表情点赞、好友请求、群邀请，以及机器人被禁言和被移出群聊等通知。

## 安装

在实例目录内执行：

```sh
akaribot module add akari-bot-adapter-onebot
```

安装完成后，守护进程按配置加载该适配器，并在 `bot_onebot.enable = true` 时启动服务。

## 配置

<ModuleConfig table="bot_onebot" secret instance="onebot" />

完整配置字段与默认值参见[配置项](config.md)。

## 必填信息

- `qq_access_token`：协议端设置的访问令牌。协议端未启用鉴权时留空。

## 监听地址与端口

- 适配器默认监听 `127.0.0.1:8080`，可以通过 `qq_host` 配置为其他 `host:port`。
- OneBot 协议端需要使用反向 WebSocket 连接，可用路径为 `/ws`、`/ws/event` 与 `/ws/api`。
- 服务启动超时时间为 120 秒。

## 平台能力

<AdapterCapabilities adapter="onebot" />

- 表情回应通过群消息表情点赞实现。
- 输入状态通过添加回应表情表示正在处理。
- 群组管理覆盖禁止发言、踢出与管理员设置。
- 合并转发按消息节点处理。
- 链接管理与内容审核分别由 core 配置 `config.enable_urlmanager` 与 `config.enable_dirty_check` 控制。

## 私信与群聊

- 群聊的目标前缀为 `QQ|Group`，私信的目标前缀为 `QQ|Private`。
- 临时会话由 `qq_enable_temp_session` 控制。
- 群聊是否必须 `@` 机器人由 core 的 `mention_required` 控制。
- 机器人默认不处理自身发送的消息。启用 `qq_enable_listening_self_message` 后，机器人也会处理自身发送的消息。
- 启用 core 的 `config.quick_confirm` 时，戳一戳会触发确认命令。
- 对于好友请求与群邀请，适配器默认仅自动同意超级用户和白名单用户发起的请求。
- 其他用户发起的请求是否自动同意，分别由 `qq_allow_approve_friend` 与 `qq_allow_approve_group_invite` 控制。
- 启用 core 的 `config.enable_tos` 后，机器人被禁止发言或被移出群聊时会写入违规记录，相关场景也会被封禁。

## 外部依赖

- 兼容 OneBot 的协议端，并配置为反向 WebSocket。
<!-- @include: @/_snippets/adapter-proxy.md -->
