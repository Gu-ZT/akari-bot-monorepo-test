# OneBot 配置项

OneBot 适配器作为反向 WebSocket 服务端运行，配置时确认监听地址与协议端路径一致。

<ModuleConfig table="bot_onebot" secret />

## 配置表 `bot_onebot`

<ModuleConfigFields table="bot_onebot" />

## 密钥表 `bot_onebot_secret`

<ModuleConfigFields table="bot_onebot_secret" />

## 填写注意事项

- 填写 `qq_host` 时仅使用 `host:port` 格式，无需添加协议前缀。
- 反向 WebSocket 的可用路径为 `/ws`、`/ws/event` 与 `/ws/api`。
<!-- @include: @/_snippets/qq-reaction-emoji.md -->
