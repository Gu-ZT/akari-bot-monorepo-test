---
title: 安装与开发
---

# bugtracker：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

执行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-bugtracker
```

安装后，管理员可以在会话中执行 <CommandInline command="module enable bugtracker" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

页面截图依赖 WebRender 的元素截图功能。未启用 WebRender 或截图失败时，机器人仅发送文本与链接。

当会话语言为 `zh_cn` 且 spx 翻译表中包含该漏洞词条时，机器人会在标题后追加 `(spx: 译文)`。翻译表会在进程内缓存，查询未缓存的漏洞编号时会重新获取并更新缓存。

当漏洞状态为 `Open` 或 `Resolved` 时，类型与状态显示在同一行。当漏洞处于其他状态时，类型与状态各自占用 1 行。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-bugtracker" />

此模块依赖以下外部服务：

- `bugs.mojang.com`：提供 Mojira 的 Jira 查询语言（JQL）搜索接口。
- `spxx-db.teahouse.team`：提供 spx 简体中文翻译表。
- WebRender：提供漏洞页面元素截图功能。
