# Matrix 配置项

填写 Matrix 适配器配置时，留意主服务器地址格式、登录会话匹配与密钥备份路径。

<ModuleConfig table="bot_matrix" secret />

## 配置表 `bot_matrix`

<ModuleConfigFields table="bot_matrix" />

## 密钥表 `bot_matrix_secret`

<ModuleConfigFields table="bot_matrix_secret" />

## 填写注意事项

- **登录会话**：`matrix_device_id` 与 `matrix_token` 必须来自同一登录会话，不一致时无法恢复登录。
- **主服务器地址**：`matrix_homeserver` 末尾包含斜杠时可能触发 `M_UNRECOGNIZED` 错误。
- **密钥备份密码短语**：`matrix_megolm_backup_passphrase` 为空时会跳过密钥备份导出。长度不超过 10 个字符时，启动日志会提示该密码短语不安全。
- **状态存储路径**：同步状态与密钥备份保存在 `data/private/matrix/matrix_store/` 目录中。
