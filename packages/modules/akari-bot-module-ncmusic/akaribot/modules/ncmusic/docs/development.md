---
title: 安装与开发
---

# ncmusic：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请运行以下命令将此模块添加至实例：

```bash
akaribot module add akari-bot-module-ncmusic
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable ncmusic" /> 启用模块。

## 配置项

<ModuleConfig table="module_ncmusic" secret />

公开配置表 `module_ncmusic` 的字段说明如下：

<ModuleConfigFields table="module_ncmusic" />

密钥配置表 `module_ncmusic_secret` 的字段说明如下：

<ModuleConfigFields table="module_ncmusic_secret" />

`ncmusic_api` 为空时，所有需要访问接口的命令都会抛出 `ConfigValueError`，提示密钥配置缺失。`manifest.toml` 将该字段列入 `credential_fields`，用于检查多实例重复配置。

模块调用的外部接口如下：

- **搜索接口**：`<ncmusic_api>/search?keywords=<keyword>`
- **详情接口**：`<ncmusic_api>/song/detail?ids=<sid>`

## 权限与平台能力

此模块的命令对所有用户开放，声明的支持语言为简体中文（`zh_cn`）。

命令 <CommandInline command="ncmusic <sid>" /> 仅对 QQ 群聊与 QQ 私聊开放，其他平台可以使用 <CommandInline command="ncmusic search" /> 与 <CommandInline command="ncmusic info" />。音乐卡片仅在 QQ 平台发送，且需要启用 `ncmusic_enable_card`，格式为 `[CQ:music,type=163,id=<sid>]`。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-ncmusic" />

此模块依赖的外部服务为 `ncmusic_api` 指定的网易云音乐 API 服务。
