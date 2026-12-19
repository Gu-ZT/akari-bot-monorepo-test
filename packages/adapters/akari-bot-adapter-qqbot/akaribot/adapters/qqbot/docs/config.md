# QQ 机器人（官方）配置项

多实例部署或启用 Webhook 时，留意账号去重规则、Markdown 开关范围与监听协议。

<ModuleConfig table="bot_qqbot" secret />

## 配置表 `bot_qqbot`

<ModuleConfigFields table="bot_qqbot" />

## 密钥表 `bot_qqbot_secret`

<ModuleConfigFields table="bot_qqbot_secret" />

## 填写注意事项

- 2 个实例的 `qq_bot_appid` 与 `qq_bot_secret` 均相同时，视为同一机器人账号。守护进程据此检查是否有多个实例使用同一账号。
- `qq_use_markdown` 控制群聊与私聊中的 Markdown 渲染、按钮、操作文本和消息节点能力。该配置仅对群聊与私聊生效，服务器频道始终以纯文本形式发送消息。
<!-- @include: @/_snippets/qq-reaction-emoji.md -->
- Webhook 模式提供 HTTP 监听。需要 HTTPS 时，由反向代理处理 TLS 加密。
