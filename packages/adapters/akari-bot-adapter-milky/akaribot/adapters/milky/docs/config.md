# Milky 配置项

本文整理了 Milky 适配器的配置项与填写注意事项。

<ModuleConfig table="bot_milky" secret />

## 配置表 `bot_milky`

<ModuleConfigFields table="bot_milky" />

## 密钥表 `bot_milky_secret`

<ModuleConfigFields table="bot_milky_secret" />

## 说明

- 适配器会自动移除 `qq_host` 末尾的斜杠，并在未填写协议前缀时补全 `http://`。
<!-- @include: @/_snippets/qq-reaction-emoji.md -->
