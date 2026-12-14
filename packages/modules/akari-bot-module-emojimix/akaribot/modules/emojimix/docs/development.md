---
title: 安装与开发
---

# emojimix：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-emojimix
```

安装完成后，管理员需要在会话中执行 `module enable emojimix` 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

合成图直接引用 Emoji Kitchen 的静态资源地址，不经过本地缓存。支持列表随模块安装包分发，保存在 `assets/emoji_data.json`，其中记录受支持的 Emoji、组合与对应的资源目录日期。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-emojimix" />

外部服务为 `www.gstatic.com`，提供 Emoji Kitchen 静态图片。
