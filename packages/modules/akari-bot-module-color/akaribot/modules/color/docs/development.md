---
title: 安装与开发
---

# color：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

使用以下命令安装此模块：

```bash
akaribot module add akari-bot-module-color
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable color" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的 `color` 命令为公开权限。此模块以 Embed 消息回复，要求运行平台支持 Embed 消息元素与图片消息。

色卡中的文本使用字体资源包提供的 Noto Sans CJK DemiLight，文本颜色根据背景亮度在黑色与白色之间自动切换。Material Design 颜色名称表随模块安装包分发，存储于 `assets/material_colors.json`。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-color" />

此模块完全离线运行，无需访问外部网络服务。所有颜色名称表均随模块安装包或依赖包分发。
