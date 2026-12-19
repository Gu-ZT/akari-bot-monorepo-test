---
title: 安装与开发
---

# color：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

执行以下命令安装：

```bash
akaribot module add akari-bot-module-color
```

由管理员在会话中执行 <CommandInline command="module enable color" /> 启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

`color` 命令为公开权限，回复使用 Embed 卡片，要求平台支持 Embed 与图片消息元素。

色卡文字采用字体资源包提供的 Noto Sans CJK DemiLight，文字颜色随背景亮度自动在黑白间切换。Material Design 颜色表随模块打包在 `assets/material_colors.json`。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-color" />

全程离线计算，颜色数据均随安装包或依赖分发。
