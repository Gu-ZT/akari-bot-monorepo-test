---
title: 安装与开发
---

# arcaea：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请执行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-arcaea
```

安装完成后，管理员需要在会话中执行 <CommandInline command="module enable arcaea" /> 启用此模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

`download`、`random` 与 `rank` 3 项命令通过 WebRender 请求官方接口，使用前需要启用 `webrender.enable` 配置项。`calc` 命令在本机离线计算。

`random` 命令会从包内 `assets/jacket/<song_id>.jpg` 读取曲绘。曲绘文件缺失时，此命令仅发送曲目名称。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-arcaea" />

此模块访问外部服务 `webapi.lowiro.com`，用于获取游戏 Android 安装包（APK）信息、曲目列表、免费曲目排行榜与付费曲目排行榜。此模块通过 WebRender 读取这些接口返回的原始响应。
