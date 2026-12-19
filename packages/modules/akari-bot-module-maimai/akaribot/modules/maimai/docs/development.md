---
title: 安装与开发
---

# maimai：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

安装命令：

```bash
akaribot module add akari-bot-module-maimai
```

安装后按需在会话中执行 <CommandInline command="module enable maimai" />、<CommandInline command="module enable chunithm" /> 或 <CommandInline command="module enable maimai-regex" />。此包包含以下模块：

<PackageCatalog package="maimai" />

`maimai` 与 `chunithm` 分别负责舞萌 DX 与 CHUNITHM 查询（命令别名分别为 `mai`、`chu`），`maimai-regex` 为自然语言句式触发的正则模块（别名为 `maimai_regex`、`mai_regex`）。

## 配置项

此包使用的配置表及其默认层与用户层路径：

<ModuleConfig table="module_maimai" secret />

公开配置表 `module_maimai` 字段：

<ModuleConfigFields table="module_maimai" />

密钥表 `module_maimai_secret` 字段：

<ModuleConfigFields table="module_maimai_secret" />

未填写落雪 `lxns_client_id` 时落雪数据源不可用，CHUNITHM 会改用水鱼作为默认数据源。`lxns_developer_token` 用于按好友码查询他人成绩。

## 权限与平台能力

<CommandInline command="maimai update" /> 与 <CommandInline command="chunithm update" /> 需要超级用户权限，其余命令公开可用。启用 `maimai-regex` 的平台需要允许机器人读取全部消息。

按模块声明支持语言，`maimai` 与 `chunithm` 为 `zh_cn`，`maimai-regex` 为 `zh_cn` 与 `zh_tw`。

B50、B30、名牌板与进度图片由 Pillow 生成，平台需支持图片消息。不支持图片时，部分命令会改为纯文本列表输出。

## 数据表

<ModuleData :list="false" />

包内声明的绑定数据表：

| 表 | 用途 |
| --- | --- |
| `module_maimai_diving_prober_bind_info` | 水鱼绑定信息（用户名、refresh token、水鱼用户 ID） |
| `module_maimai_lxns_prober_bind_info` | 落雪绑定信息（refresh token） |

2 张表均以 Union ID 为主键，绑定数据按用户跨会话保存。带 `--purge-data` 卸载时，CLI 会按 `manifest.toml` 的 `owned_tables` 清理这些数据表。

## 依赖与外部服务

运行依赖列表：

<PackageDependencies package="akari-bot-module-maimai" />

外部数据来源：

- 水鱼查分器（`https://www.diving-fish.com`）：舞萌 DX 曲目数据、成绩、排行榜与封面。
- 落雪咖啡屋（`https://maimai.lxns.net`、`https://lxns.org`）：CHUNITHM 曲目数据与封面、成绩查询及 OAuth 授权。
- 别名服务（`https://www.yuzuchan.moe`）：曲目别名数据，由每日 0 点运行的定时任务自动更新。

包内 `assets/` 存放段位认定与宴会场资料，`migrations/` 存放绑定数据表的迁移脚本。
