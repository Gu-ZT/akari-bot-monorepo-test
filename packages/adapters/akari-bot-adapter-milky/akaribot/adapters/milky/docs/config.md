# Milky 配置项

连接 Milky 协议端前，先确认 HTTP 服务地址与鉴权令牌。

<ModuleConfig table="bot_milky" secret />

## 配置表 `bot_milky`

<ModuleConfigFields table="bot_milky" />

## 密钥表 `bot_milky_secret`

<ModuleConfigFields table="bot_milky_secret" />

## 填写注意事项

- 适配器会自动移除 `qq_host` 末尾的斜杠，并在未填写协议前缀时补全 `http://`。
<!-- @include: @/_snippets/qq-reaction-emoji.md -->
