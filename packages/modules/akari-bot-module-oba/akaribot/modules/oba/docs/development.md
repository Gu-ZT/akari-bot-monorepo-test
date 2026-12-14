---
title: 安装与开发
---

# oba：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-oba
```

安装后，管理员需要在会话中执行 `module enable oba` 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的所有命令对普通用户开放，不要求管理员或超级用户权限。模块未声明平台限制，所有已接入的平台均可以使用。赞助商横幅以图片消息发送，目标平台需要支持发送图片才能展示。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-oba" />

外部服务为 OpenBMCLAPI（`https://bd.bangbang93.com/openbmclapi`），模块调用其仪表盘（`metric/dashboard`）、版本（`metric/version`）、排行榜（`metric/rank`）与赞助商（`sponsor` / `sponsor/<id>`）接口。
