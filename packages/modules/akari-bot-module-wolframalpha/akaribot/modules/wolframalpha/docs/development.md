---
title: 安装与开发
---

# wolframalpha：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-wolframalpha
```

安装后，管理员需要在会话中执行 `module enable wolframalpha` 启用模块。

## 配置项

<ModuleConfig table="module_wolframalpha_secret" />

<ModuleConfigFields table="module_wolframalpha_secret" />

`manifest.toml` 将该字段列入 `credential_fields`，框架在启动时据此检查密钥是否重复。未填写时，两条命令均会返回配置缺失错误。

## 权限与平台能力

此模块的命令对普通用户开放，不要求管理员或超级用户权限。模块未声明平台限制，所有已接入的平台均可以使用。

此模块声明支持的语言为英语（`en_us`）。`wolframalpha` 主命令的结果以图片消息发送，目标平台需要支持发送图片。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-wolframalpha" />

外部服务为 `http://api.wolframalpha.com/v1/simple` 与 `http://api.wolframalpha.com/v1/result`。
