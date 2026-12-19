---
title: 安装与开发
---

# maimai：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请使用以下 CLI 命令安装此模块包：

```bash
akaribot module add akari-bot-module-maimai
```

安装后，管理员需要在会话中按需执行 <CommandInline command="module enable maimai" />、<CommandInline command="module enable chunithm" /> 或 <CommandInline command="module enable maimai-regex" /> 启用对应模块。此包提供以下模块：

<PackageCatalog package="maimai" />

其中 `maimai` 与 `chunithm` 分别提供舞萌 DX 与 CHUNITHM 查询（命令别名分别为 `mai` 与 `chu`），`maimai-regex` 是以自然语言句式触发的正则表达式模块（别名为 `maimai_regex` 与 `mai_regex`）。

## 配置项

以下列出此包使用的配置表及其默认层与用户层路径：

<ModuleConfig table="module_maimai" secret />

公开配置表 `module_maimai` 包含以下字段：

<ModuleConfigFields table="module_maimai" />

密钥配置表 `module_maimai_secret` 包含以下字段：

<ModuleConfigFields table="module_maimai_secret" />

未填写落雪的 `lxns_client_id` 时，落雪数据源不可用，CHUNITHM 的默认数据源为水鱼。开发者令牌 `lxns_developer_token` 用于按照好友码查询任意玩家的成绩。

## 权限与平台能力

<CommandInline command="maimai update" /> 与 <CommandInline command="chunithm update" /> 要求超级用户权限，其余命令对所有用户开放。`maimai-regex` 为正则表达式模块，启用该模块的平台需要允许机器人读取全部消息。

支持语言按模块声明，其中 `maimai` 与 `chunithm` 为 `zh_cn`，`maimai-regex` 为 `zh_cn` 与 `zh_tw`。

B50、B30、名牌板与进度图片由 Pillow 生成，平台需要支持图片消息。若目标平台不支持发送图片，部分命令以纯文本列表形式返回结果。

## 数据表

<ModuleData :list="false" />

此包声明的绑定数据表及用途如下：

| 表 | 用途 |
| --- | --- |
| `module_maimai_diving_prober_bind_info` | 水鱼绑定信息（用户名、refresh token、水鱼用户 ID） |
| `module_maimai_lxns_prober_bind_info` | 落雪绑定信息（refresh token） |

上述数据表均以 Union ID 为主键，绑定数据按用户跨会话保存。执行卸载命令并指定 `--purge-data` 时，CLI 会依据 `manifest.toml` 中的 `owned_tables` 清理这些数据表。

## 依赖与外部服务

此包的运行依赖如下：

<PackageDependencies package="akari-bot-module-maimai" />

此包从水鱼查分器（`https://www.diving-fish.com`）获取曲目数据、成绩、排行榜与曲目封面资源，通过落雪咖啡屋（`https://maimai.lxns.net` 与 `https://lxns.org`）获取 CHUNITHM 曲目数据与封面并完成成绩查询与 OAuth 授权，并从 `https://www.yuzuchan.moe` 获取曲目别名数据。

包内 `assets/` 目录存放段位认定与宴会场资料，`migrations/` 目录存放绑定数据表的迁移脚本。定时任务在每日 0 点自动更新曲目别名。
