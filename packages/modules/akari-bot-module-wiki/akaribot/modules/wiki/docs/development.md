---
title: 安装与开发
---

# wiki：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-wiki
```

安装后，管理员需在会话中分别执行 <CommandInline command="module enable <模块名称>" /> 启用所需的子模块。

## 模块

本包注册了页面查询、内联解析、URL 审核、机器人账号、日志订阅与周报推送等子模块，命令、别名与权限参见[使用方法](index.md)。

<PackageCatalog package="akari-bot-module-wiki" />

## 配置项

`wiki` 配置表的位置与覆盖方式：

<ModuleConfig table="module_wiki" />

配置表字段说明：

<ModuleConfigFields table="module_wiki" />

设置未列入全局允许列表且未被阻止的 Wiki 时，成功提示后会附带 `wiki_allowlist_url` 指定的申请地址。目标站点已在阻止列表中时拒绝设置。

## 权限与平台能力

- `wiki`：查询、搜索、随机页面、魔术字、InterWiki 查看与请求标头查看对所有用户开放。场景配置类子命令需要会话管理员权限，包括默认站点（<CommandInline command="wiki set" />）、InterWiki（<CommandInline command="wiki iw add" /> 与 <CommandInline command="wiki iw remove" />）、请求标头（<CommandInline command="wiki headers add" />、<CommandInline command="wiki headers remove" /> 与 <CommandInline command="wiki headers reset" />）、前缀（<CommandInline command="wiki prefix set" /> 与 <CommandInline command="wiki prefix reset" />），以及 <CommandInline command="wiki redlink" />、<CommandInline command="wiki render" /> 与 <CommandInline command="wiki style" />（仅限 QQ 官方机器人的群聊与私聊）。
- `wiki-audit`、`wiki-bot` 与 `wikilog`：均需超级用户权限。`wikilog` 在代码中同时声明了 `required_admin=True` 与 `required_superuser=True`，框架按更严格的超级用户门槛校验。
- `wiki-inline`：通过正则表达式直接匹配消息内容触发，无命令前缀要求。

运行条件与平台差异：

- 页面截图与部分 Infobox 预览依赖 WebRender，未启用时回复纯文本或网页链接。
- 在 QQ 平台执行 <CommandInline command="rc" /> 与 <CommandInline command="ab" /> 时，具备合并转发或 WebRender 能力则优先返回合并转发消息或渲染图片，否则退回纯文本。
- URL 允许列表与阻止列表由 core 全局规则管理，未通过检查的 Wiki 会被阻止或标记为不信任。
- `wikilog` 每 60 秒轮询 1 次监控列表中的 Wiki 站点。全局 URL 策略生效时，被监控地址必须位于允许列表内。
- `weekly` 支持简体中文与繁体中文，繁体中文请求使用 `variant=zh-tw`。

## 数据表

<ModuleData :list="false" />

包内 `migrations/` 目录提供以下数据表的结构迁移脚本，其中 `module_wiki_target_set_info` 与 `module_wikilog_target_set_info` 按场景隔离：

| 表 | 内容 |
| --- | --- |
| `module_wiki_target_set_info` | 场景级默认 Wiki、InterWiki、请求标头与前缀 |
| `module_wiki_site_info` | Wiki 站点信息缓存与更新时间 |
| `module_wiki_bot_account_list` | Wiki 机器人账号与密码 |
| `module_wikilog_target_set_info` | 日志监控目标、过滤器、最近更改筛选、备注与登录状态检查开关 |

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-wiki" />

外部接口与渲染依赖：

- **Wiki 站点**：请求目标站点的 `api.php`，站点信息缓存在 `module_wiki_site_info`。
- **每周页面**：`https://zh.minecraft.wiki`。
- **茶馆周报**：`https://lakeus.xyz/api.php?action=featuredfeed&feed=teahouse-weekly&feedformat=atom`。
- **截图渲染**：页面截图与 Infobox 预览依赖 WebRender。
