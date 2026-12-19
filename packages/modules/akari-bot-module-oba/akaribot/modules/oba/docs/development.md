---
title: 安装与开发
---

# oba：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请运行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-oba
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable oba" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的所有命令对所有用户开放，适用于全部已接入平台。机器人会以图片消息发送赞助商横幅，目标平台需要支持发送图片才能展示。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-oba" />

此模块从 OpenBMCLAPI（`https://bd.bangbang93.com/openbmclapi`）获取数据，调用以下接口：

- `metric/dashboard`：获取实时仪表盘数据。
- `metric/version`：获取最新版本信息。
- `metric/rank`：获取节点排行榜数据。
- `sponsor`：获取随机节点赞助商 ID。
- `sponsor/<id>`：获取指定赞助商的名称、网站与横幅信息。
