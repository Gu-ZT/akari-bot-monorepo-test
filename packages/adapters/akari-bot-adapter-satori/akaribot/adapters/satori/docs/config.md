# Satori 配置项

本文整理了 Satori 适配器的配置项与填写注意事项。

<ModuleConfig table="bot_satori" secret />

## 配置表 `bot_satori`

<ModuleConfigFields table="bot_satori" />

## 密钥表 `bot_satori_secret`

<ModuleConfigFields table="bot_satori_secret" />

## 说明

- `satori_host` 用于填写主机名或 IP 地址，无需包含协议前缀与端口。是否使用 TLS 由 `satori_secure` 控制。
- `satori_path` 用于指定事件与接口地址的路径前缀。缺少前导斜杠时，适配器会自动补全，为空时连接服务端根路径。
- 服务端启用鉴权时必须填写 `satori_token`，取值与服务端一致。仅当该字段非空时，适配器才会发送访问令牌。
- 适配器将 `satori_admin_roles` 与成员的角色 ID 或角色名称比对，不区分大小写。匹配的成员按平台原生管理员处理。
- 仅当 `satori_typing_emoji` 或 `satori_limited_emoji` 非空时，适配器才会在群聊的触发消息上添加对应回应表情。
- `satori_timeout` 作用于 API 请求与媒体上传，单位为秒。
