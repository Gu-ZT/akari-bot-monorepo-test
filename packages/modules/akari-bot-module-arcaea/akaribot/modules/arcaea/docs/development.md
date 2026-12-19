---
title: 安装与开发
---

# arcaea：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

安装命令：

```bash
akaribot module add akari-bot-module-arcaea
```

由管理员在会话中执行 <CommandInline command="module enable arcaea" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

`download`、`random` 与 `rank` 3 项命令依赖 WebRender 访问官方接口，需要启用 `webrender.enable`。`calc` 命令在本地离线完成计算。

`random` 命令会读取包内 `assets/jacket/<song_id>.jpg` 作为曲绘。文件缺失时仅发送曲目名称。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-arcaea" />

外部接口位于 `webapi.lowiro.com`，提供游戏 Android 安装包（APK）信息、曲目列表以及免费与付费曲目排行榜，均经由 WebRender 获取原始响应。
