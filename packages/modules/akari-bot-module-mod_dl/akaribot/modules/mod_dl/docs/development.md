---
title: 安装与开发
---

# mod-dl：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-mod_dl
```

安装后，管理员在会话中执行 <CommandInline command="module enable mod-dl" /> 启用。可按需与 `mcmod` 搭配使用，也可单独部署。

## 配置项

密钥配置表 `module_mod_dl_secret` 的路径与覆盖方式：

<ModuleConfig table="module_mod_dl_secret" />

字段说明：

<ModuleConfigFields table="module_mod_dl_secret" />

`curseforge_api_key` 为空时，CurseForge 请求自动改走 `https://mcim.z0z0r4.top` 镜像。填入密钥后直连官方接口并携带 `x-api-key` 请求标头。该字段已列入 `manifest.toml` 的 `credential_fields`，供框架启动时检查重复密钥。

## 权限与平台能力

命令对所有用户开放，适用于全部已接入平台，交互过程依赖会话内的连续回复。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mod_dl" />

搜索与文件信息取自 `https://api.modrinth.com/v2` 与 `https://api.curseforge.com/v1`（无密钥时改走镜像站），单站每次最多返回 10 条结果。未指定版本时，Modrinth 候选版本来自项目版本列表，CurseForge 候选版本来自 `latestFilesIndexes` 中的游戏版本。
