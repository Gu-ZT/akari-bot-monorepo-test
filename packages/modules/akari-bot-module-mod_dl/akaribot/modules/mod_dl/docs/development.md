---
title: 安装与开发
---

# mod-dl：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-mod_dl
```

安装后，管理员需要在会话中执行 `module enable mod-dl` 启用模块。此模块建议与 `mcmod` 模块搭配使用。

## 配置项

<ModuleConfig table="module_mod_dl_secret" />

<ModuleConfigFields table="module_mod_dl_secret" />

未填写密钥时，CurseForge 请求改用 `https://mcim.z0z0r4.top` 镜像。填写密钥后，请求直接连接官方接口并携带 `x-api-key`。`manifest.toml` 将该字段列入 `credential_fields`，框架在启动时据此检查密钥是否重复。

## 权限与平台能力

此模块的命令对普通用户开放，不要求管理员或超级用户权限。模块未声明平台限制，所有已接入的平台均可以使用。搜索与版本选择依赖会话内的连续回复。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mod_dl" />

搜索与文件信息来自 `https://api.modrinth.com/v2` 与 `https://api.curseforge.com/v1`，未配置密钥时改用 `https://mcim.z0z0r4.top` 镜像服务。

两个站点每次搜索至多返回 10 条结果。未指定版本时，Modrinth 的候选版本取自项目的版本列表，CurseForge 的候选版本取自 `latestFilesIndexes` 中的游戏版本。`mcmod` 仅为搭配建议，不构成依赖。
