---
title: 安装与开发
---

# ncmusic：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-ncmusic
```

管理员在会话中执行 <CommandInline command="module enable ncmusic" /> 后启用。

## 配置项

<ModuleConfig table="module_ncmusic" secret />

公开配置表 `module_ncmusic` 的字段：

<ModuleConfigFields table="module_ncmusic" />

密钥配置表 `module_ncmusic_secret` 的字段：

<ModuleConfigFields table="module_ncmusic_secret" />

`ncmusic_api` 为空时，访问接口的命令均会抛出 `ConfigValueError`。该字段已列入 `manifest.toml` 的 `credential_fields`，用于检查多实例重复配置。

调用接口路径：

- **搜索**：`<ncmusic_api>/search?keywords=<keyword>`
- **详情**：`<ncmusic_api>/song/detail?ids=<sid>`

## 权限与平台能力

命令对所有用户开放，支持语言为简体中文（`zh_cn`）。<CommandInline command="ncmusic <sid>" /> 仅限 QQ 群聊与 QQ 私聊，其他平台可使用 <CommandInline command="ncmusic search" /> 与 <CommandInline command="ncmusic info" />。

音乐卡片仅在 QQ 平台且启用 `ncmusic_enable_card` 时发送，格式为 `[CQ:music,type=163,id=<sid>]`。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-ncmusic" />

外部依赖为 `ncmusic_api` 指定的网易云音乐 API 服务。
