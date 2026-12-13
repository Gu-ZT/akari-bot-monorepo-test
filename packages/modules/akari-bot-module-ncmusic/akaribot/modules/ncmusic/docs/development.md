---
title: 安装与开发
---

# ncmusic：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-ncmusic
```

安装后，管理员需要在会话中执行 `module enable ncmusic` 启用模块。

## 配置项

<ModuleConfig table="module_ncmusic" />

<ModuleConfigFields table="module_ncmusic" />

`ncmusic_api` 声明为敏感项，实际写入同一文件的 `module_ncmusic_secret` 表。

<ModuleConfigFields table="module_ncmusic_secret" />

`ncmusic_api` 为空时，所有需要访问接口的命令都会返回配置缺失错误（`manifest.toml` 同时将其列为多实例查重字段）：

- **搜索接口**：`<ncmusic_api>/search?keywords=<keyword>`
- **详情接口**：`<ncmusic_api>/song/detail?ids=<sid>`

## 权限与平台能力

此模块的命令对普通用户开放，不要求管理员或超级用户权限。模块声明的支持语言为简体中文。

按 ID 获取音乐的命令仅对 QQ 群聊与 QQ 私聊开放，其他平台仍可以使用搜索与详情命令。卡片消息仅在 QQ 中发送，并且要求启用 `ncmusic_enable_card`，形式为 `[CQ:music,type=163,id=<sid>]`。

## 数据表

<ModuleData />

## 依赖与外部服务

此模块依赖 `akari-bot-core`。外部服务是 `ncmusic_api` 指定的网易云音乐 API 服务。
