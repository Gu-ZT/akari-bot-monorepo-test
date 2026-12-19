---
title: 安装与开发
---

# mod-dl：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

执行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-mod_dl
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable mod-dl" /> 启用模块。此模块建议与 `mcmod` 模块搭配使用。

## 配置项

此模块使用密钥配置表 `module_mod_dl_secret`，配置文件路径如下：

<ModuleConfig table="module_mod_dl_secret" />

配置表包含以下字段：

<ModuleConfigFields table="module_mod_dl_secret" />

说明：

- `curseforge_api_key` 为空时，CurseForge 请求改用 `https://mcim.z0z0r4.top` 镜像服务。填写密钥后，请求直接连接官方接口并携带 `x-api-key` 请求标头。
- 该字段已列入 `manifest.toml` 的 `credential_fields`，框架在启动时会据此检查密钥是否重复。

## 权限与平台能力

此模块的命令对所有用户开放，适用于全部已接入平台。搜索与版本选择依赖会话内的连续回复。

## 数据表

<ModuleData />

## 依赖与外部服务

此模块的运行依赖如下：

<PackageDependencies package="akari-bot-module-mod_dl" />

说明：

- 搜索与文件信息来自 `https://api.modrinth.com/v2` 与 `https://api.curseforge.com/v1`。未配置密钥时，CurseForge 请求改用 `https://mcim.z0z0r4.top` 镜像服务。
- 2 个站点每次搜索最多返回 10 条结果。未指定版本时，Modrinth 的候选版本来自项目版本列表，CurseForge 的候选版本来自 `latestFilesIndexes` 中的游戏版本。
- `mcmod` 仅为可选搭配模块，你可以单独安装此模块。
