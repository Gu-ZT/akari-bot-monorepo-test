---
title: 安装与开发
---

# wiki：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请在实例环境中运行以下命令安装该包：

```bash
akaribot module add akari-bot-module-wiki
```

安装后，管理员需要在会话中分别执行 <CommandInline command="module enable <模块名称>" /> 启用对应的模块。

## 模块

该包注册了页面查询、内联解析、URL 审核、机器人账号、日志订阅与周报推送等模块。各模块的命令、别名与权限参见[使用方法](index.md)。

以下目录列出该包提供的全部模块：

<PackageCatalog package="akari-bot-module-wiki" />

## 配置项

`wiki` 模块的配置表位置与覆盖方式如下：

<ModuleConfig table="module_wiki" />

各配置字段的说明与默认值如下：

<ModuleConfigFields table="module_wiki" />

设置未列入全局允许列表且未被阻止的 Wiki 时，成功提示后会附带 `wiki_allowlist_url` 对应的申请地址。若目标站点已列入阻止列表，命令会拒绝设置。

## 权限与平台能力

各命令与模块的权限要求如下：

- `wiki` 的查询、搜索、随机页面、魔术字、InterWiki 查看与请求标头查看对所有用户公开。
- `wiki` 的场景配置类子命令需要会话管理员权限，包括默认站点（<CommandInline command="wiki set" />）、InterWiki（<CommandInline command="wiki iw add" /> 与 <CommandInline command="wiki iw remove" />）、请求标头（<CommandInline command="wiki headers add" />、<CommandInline command="wiki headers remove" /> 与 <CommandInline command="wiki headers reset" />）、前缀（<CommandInline command="wiki prefix set" /> 与 <CommandInline command="wiki prefix reset" />），以及 <CommandInline command="wiki redlink" />、<CommandInline command="wiki render" /> 与 <CommandInline command="wiki style" />。其中 <CommandInline command="wiki style" /> 仅限 QQ（官方）机器人的群聊与私聊。
- `wiki-audit`、`wiki-bot` 与 `wikilog` 均需要超级用户权限。`wikilog` 在代码中同时声明了 `required_admin=True` 与 `required_superuser=True`，按框架权限校验规则以更严格的超级用户门槛为准。
- `wiki-inline` 通过正则表达式直接匹配消息内容触发，无命令前缀要求。

运行机制与平台能力约束如下：

- 页面截图与部分 Infobox 预览依赖 WebRender。未启用 WebRender 时，页面回复展示为纯文本或网页链接。
- 在 QQ 平台执行 <CommandInline command="rc" />（最近更改）与 <CommandInline command="ab" />（滥用过滤器日志）时，若平台支持合并转发节点或实例已启用 WebRender，命令优先返回合并转发消息或渲染图片，否则展示为纯文本。
- URL 允许列表与阻止列表由 core 的全局规则管理。未通过检查的 Wiki 会被阻止，或被标记为不信任。
- `wikilog` 每 60 秒轮询 1 次已加入监控列表的 Wiki 站点。全局 URL 策略生效时，被监控 Wiki 的地址必须在允许列表内。
- `weekly` 支持简体中文与繁体中文，繁体中文请求使用 `variant=zh-tw`。

## 数据表

<ModuleData :list="false" />

各数据表的用途如下：

| 表 | 内容 |
| --- | --- |
| `module_wiki_target_set_info` | 场景级默认 Wiki、InterWiki、请求标头与前缀 |
| `module_wiki_site_info` | Wiki 站点信息缓存与更新时间 |
| `module_wiki_bot_account_list` | Wiki 机器人账号与密码 |
| `module_wikilog_target_set_info` | 日志监控目标、过滤器、最近更改筛选、备注与登录状态检查开关 |

`module_wiki_target_set_info` 与 `module_wikilog_target_set_info` 按场景划分所属范围。包内 `migrations/` 目录提供数据表结构迁移脚本。

## 依赖与外部服务

该包的运行依赖如下：

<PackageDependencies package="akari-bot-module-wiki" />

外部服务接口如下：

- **Wiki 站点**：通过目标站点的 `api.php` 查询页面，站点信息缓存在 `module_wiki_site_info` 数据表中。
- **每周页面**：来自 `https://zh.minecraft.wiki`。
- **茶馆周报**：来自 `https://lakeus.xyz/api.php?action=featuredfeed&feed=teahouse-weekly&feedformat=atom`。
- **截图渲染**：页面截图与 Infobox 预览依赖 WebRender。
