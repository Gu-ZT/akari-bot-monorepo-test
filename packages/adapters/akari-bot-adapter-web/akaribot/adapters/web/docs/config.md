# Web 控制台配置项

调整监听端口、跨域来源或 JWT 密钥前，留意端口顺延与令牌失效规则。

<ModuleConfig table="bot_web" secret />

## 配置表 `bot_web`

<ModuleConfigFields table="bot_web" />

## 密钥表 `bot_web_secret`

<ModuleConfigFields table="bot_web_secret" />

## 填写注意事项

- **端口顺延**：`web_port` 被占用时，服务从该端口起逐个向后尝试，最多尝试 100 个端口。端口均不可用时，Web 适配器进程退出。
- **心跳参数**：心跳参数通过 `/api/init` 提供给 WebUI。
- **令牌失效**：修改 `jwt_secret` 会使已签发的令牌全部失效。
- **列表语法**：`allow_origins` 与 `forwarded_allow_ips` 使用列表语法，例如 `["https://example.com"]`。
