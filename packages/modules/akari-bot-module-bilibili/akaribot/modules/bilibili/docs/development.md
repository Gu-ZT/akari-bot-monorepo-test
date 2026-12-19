---
title: 安装与开发
---

# bilibili：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请使用以下命令安装此模块：

```bash
akaribot module add akari-bot-module-bilibili
```

安装完成后，管理员需要在会话中执行 <CommandInline command="module enable bilibili" /> 启用此模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块通过 WebRender 以 `stealth` 模式请求 `api.bilibili.com`，因此实例需要启用 `webrender.enable`。在 Discord 平台中，此模块以 Embed 卡片形式输出，要求平台适配器支持 Embed 消息元素与图片消息。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-bilibili" />

此模块使用 `httpx` 解析短链接跳转。外部服务包括 `api.bilibili.com`（通过 WebRender 访问）与 `b23.tv` 短链接跳转服务。
