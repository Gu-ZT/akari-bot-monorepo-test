# Satori 配置项

Satori 适配器作为客户端连接服务端，配置时注意地址拆分、路径前缀与鉴权令牌。

<ModuleConfig table="bot_satori" secret />

## 配置表 `bot_satori`

<ModuleConfigFields table="bot_satori" />

## 密钥表 `bot_satori_secret`

<ModuleConfigFields table="bot_satori_secret" />

## 填写注意事项

- **地址与 TLS**：`satori_host` 仅填写主机名或 IP 地址，无需包含协议前缀与端口。是否使用 TLS 由 `satori_secure` 控制。
- **路径前缀**：`satori_path` 指定事件与接口地址的路径前缀。缺少前导斜杠时，适配器会自动补全，为空时连接服务端根路径。
- **鉴权令牌**：服务端启用鉴权时必须填写 `satori_token`，取值与服务端一致。仅当该字段非空时，适配器才会发送访问令牌。
- **管理员角色**：适配器将 `satori_admin_roles` 与成员的角色 ID 或角色名称比对，不区分大小写。匹配的成员按平台原生管理员处理。
- **群聊回应表情**：仅当 `satori_typing_emoji` 或 `satori_limited_emoji` 非空时，适配器才会在群聊的触发消息上添加对应回应表情。
- **请求超时**：`satori_timeout` 作用于 API 请求与媒体上传，单位为秒。
