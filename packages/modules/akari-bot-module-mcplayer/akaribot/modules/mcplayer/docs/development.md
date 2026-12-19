---
title: 安装与开发
---

# mcplayer：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请运行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-mcplayer
```

安装完成后，管理员需要在会话中执行 <CommandInline command="module enable mcplayer" /> 命令以启用此模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对所有用户开放，适用于全部已接入平台（`available_for` 使用默认值 `*`）。成功获取皮肤与渲染图时，此命令会发送图片消息，因此目标平台需要支持发送图片。

## 数据表

<ModuleData />

披风图片的缓存文件保存在 core 的缓存目录下，文件名为 `<uuid>_fixed.png`。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mcplayer" />

外部服务接口如下：

- **`api.mojang.com`**：用于按 UUID 查询玩家名称（`user/profile`），以及按玩家名称查询 UUID（`users/profiles/minecraft`）。
- **`crafatar.com`**：提供渲染图、皮肤与披风资源。

结果中的 NameMC 链接根据玩家名称直接拼接生成，指向 `namemc.com`。
