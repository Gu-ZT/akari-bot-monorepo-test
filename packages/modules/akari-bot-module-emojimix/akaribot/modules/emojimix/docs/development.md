---
title: 安装与开发
---

# emojimix：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

安装命令：

```bash
akaribot module add akari-bot-module-emojimix
```

由管理员在会话中执行 <CommandInline command="module enable emojimix" /> 启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

合成图片直接引用 Emoji Kitchen 的远程静态资源地址。支持列表随包分发，存于 `assets/emoji_data.json`，记录了支持的 Emoji、可合成组合及资源目录日期。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-emojimix" />

静态合成图片由 `www.gstatic.com` 的 Emoji Kitchen 服务提供。
