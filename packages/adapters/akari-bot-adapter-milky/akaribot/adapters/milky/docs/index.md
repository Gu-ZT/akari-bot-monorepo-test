# Milky 适配器

Milky 适配器通过 Milky 协议端连接 QQ，接入群聊和私聊。好友请求和群邀请也由适配器处理。

## 平台概述

适配器作为 HTTP 客户端连接 Milky 协议端，订阅事件流并调用协议端接口收发消息。事件流断开后，适配器每隔 5 秒重连一次。

## 安装

请在实例目录中执行以下命令：

```sh
akaribot module add akari-bot-adapter-milky
```

安装完成后，守护进程按配置加载该适配器，并在 `bot_milky.enable = true` 时启动服务。

## 配置

<ModuleConfig table="bot_milky" secret instance="milky" />

完整配置字段与默认值参见[配置项](config.md)。

## 必填信息

- `qq_host`：Milky 协议端 HTTP 服务的基础地址，未填写协议前缀时按 `http://` 处理。
- `qq_access_token`：协议端要求鉴权时填写，与协议端配置一致。

## 连接方式

适配器主动连接 `qq_host`，无需配置本机监听端口。

## 平台能力

<AdapterCapabilities adapter="milky" />

说明：

- 表情回应仅在群聊中可用。
- 输入状态通过为消息添加回应表情表示正在处理。
- 群组管理包括禁止发言、移出群聊与管理员设置。
- 合并转发按消息节点处理。
- 链接管理与内容审核分别由 core 配置 `config.enable_urlmanager` 与 `config.enable_dirty_check` 控制。

## 私聊与群聊

- 群聊的目标前缀为 `QQ|Group`，私聊的目标前缀为 `QQ|Private`。2 个前缀同属 `QQ` 客户端身份。
- 临时会话由 `qq_enable_temp_session` 控制。
- 群聊是否必须 `@` 机器人由 core 的 `config.mention_required` 控制。
- 机器人默认忽略自身发送的消息。启用 `qq_enable_listening_self_message` 后，机器人也会处理自身发送的消息。
- 对于好友请求与群邀请，适配器默认仅自动同意超级用户和白名单用户发起的请求。
- 其他用户发起的好友请求与群邀请，分别由 `qq_allow_approve_friend` 与 `qq_allow_approve_group_invite` 控制。

## 外部依赖

- 可用的 Milky 协议端及其 HTTP 服务。
<!-- @include: @/_snippets/adapter-proxy.md -->
