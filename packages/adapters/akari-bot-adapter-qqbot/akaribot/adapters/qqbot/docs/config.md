# QQ 机器人（官方）配置项

本文整理了 QQ 机器人（官方）适配器的配置项与填写注意事项。

<ModuleConfig table="bot_qqbot" secret />

## 配置表 `bot_qqbot`

<ModuleConfigFields table="bot_qqbot" />

## 密钥表 `bot_qqbot_secret`

<ModuleConfigFields table="bot_qqbot_secret" />

## 说明

- 两个实例的 `qq_bot_appid` 与 `qq_bot_secret` 均相同时，视为同一个机器人账号。守护进程据此检查是否有多个实例使用同一个账号。
- `qq_use_markdown` 同时控制按钮、动作文本和消息节点能力。服务器频道不受该配置影响。
<!-- @include: @/_snippets/qq-reaction-emoji.md -->
- Webhook 模式提供 HTTP 监听。需要 HTTPS 时，由反向代理处理 TLS。
