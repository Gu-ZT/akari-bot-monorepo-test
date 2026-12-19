---
title: 安装与开发
---

# oba：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-oba
```

管理员在会话中执行 <CommandInline command="module enable oba" /> 后启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

全部命令对所有用户开放，适用于全部已接入平台。赞助商横幅以图片消息发送，目标平台需支持发送图片才能展示。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-oba" />

数据取自 OpenBMCLAPI（`https://bd.bangbang93.com/openbmclapi`）：

- `metric/dashboard`：实时仪表盘数据。
- `metric/version`：最新版本信息。
- `metric/rank`：节点排行榜数据。
- `sponsor`：随机节点赞助商 ID。
- `sponsor/<id>`：指定赞助商的名称、网站与横幅信息。
