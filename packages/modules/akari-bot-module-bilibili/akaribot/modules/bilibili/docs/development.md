---
title: 安装与开发
---

# bilibili：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

安装命令：

```bash
akaribot module add akari-bot-module-bilibili
```

由管理员在会话中执行 <CommandInline command="module enable bilibili" /> 启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

视频接口 `api.bilibili.com` 经由 WebRender 的 `stealth` 模式请求，实例必须启用 `webrender.enable`。在 Discord 平台中，输出形式为 Embed 卡片，适配器需要支持 Embed 与图片消息元素。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-bilibili" />

短链接跳转通过 `httpx` 解析。外部服务包括 `api.bilibili.com`（经由 WebRender 访问）和 `b23.tv` 短链接服务。
