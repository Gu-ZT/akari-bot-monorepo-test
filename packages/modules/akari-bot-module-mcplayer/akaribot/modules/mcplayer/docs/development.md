---
title: 安装与开发
---

# mcplayer：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

安装模块：

```bash
akaribot module add akari-bot-module-mcplayer
```

安装后，管理员在会话中执行 <CommandInline command="module enable mcplayer" /> 即可启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

命令对所有用户开放，适用于全部已接入平台（`available_for` 使用默认值 `*`）。皮肤与渲染图以图片消息发送，目标平台需支持发送图片。

## 数据表

<ModuleData />

披风缓存文件写入 core 缓存目录，命名为 `<uuid>_fixed.png`。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mcplayer" />

运行时会访问以下外部接口：

- **`api.mojang.com`**：按 UUID 查询玩家名称（`user/profile`），以及按玩家名称反查 UUID（`users/profiles/minecraft`）。
- **`crafatar.com`**：提供渲染图、皮肤与披风图片。

NameMC 链接基于玩家名称直接拼接，指向 `namemc.com`。
