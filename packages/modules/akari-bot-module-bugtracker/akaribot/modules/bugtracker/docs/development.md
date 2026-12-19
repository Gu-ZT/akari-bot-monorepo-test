---
title: 安装与开发
---

# bugtracker：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

运行以下命令安装包：

```bash
akaribot module add akari-bot-module-bugtracker
```

管理员在会话中执行 <CommandInline command="module enable bugtracker" /> 后启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

漏洞页面截图依赖 WebRender 的元素截图功能。未启用 WebRender 或截图失败时，仅发送文本与链接。

会话语言为 `zh_cn` 且 spx 翻译表中收录了该词条时，标题后会追加 `(spx: 译文)`。翻译表缓存在进程内，查询到未缓存的漏洞编号时会重新拉取并刷新缓存。

漏洞状态为 `Open` 或 `Resolved` 时，类型与状态合并在同一行显示。其他状态则各自占 1 行。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-bugtracker" />

外部服务清单：

- `bugs.mojang.com`：Mojira 的 Jira 查询语言（JQL）搜索接口。
- `spxx-db.teahouse.team`：spx 简体中文翻译表。
- WebRender：漏洞页面元素截图服务。
