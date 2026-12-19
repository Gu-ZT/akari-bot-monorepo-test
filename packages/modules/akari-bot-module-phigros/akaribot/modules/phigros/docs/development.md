---
title: 安装与开发
---

# phigros：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-phigros
```

管理员在会话中执行 <CommandInline command="module enable phigros" /> 后启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

- <CommandInline command="phigros update" />：需要超级用户权限。
- <CommandInline command="phigros login" />：仅限私聊，平台支持图片时发送二维码与授权链接，否则仅发送链接。
- <CommandInline command="phigros bind" />：在 Discord 频道、KOOK 群组、Matrix 房间、QQ 群聊、QQBot 群聊与频道、Telegram 群组与超级群组中执行时，机器人会先发送警告并撤回命令消息。

<CommandInline command="phigros b30" /> 生成图片依赖 `akari-bot-assets-fonts` 提供的字体。<CommandInline command="phigros score" />、<CommandInline command="phigros song" /> 与 <CommandInline command="phigros random" /> 在本机存在对应封面时会附带发送。

## 数据表

<ModuleData />

`module_phigros_bind_info` 数据表结构（迁移脚本位于包内 `migrations/` 目录）：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `union_id` | 字符串，主键 | 用户 Union ID |
| `session_token` | 字符串 | 云存档会话令牌 |
| `username` | 字符串 | 玩家昵称 |
| `is_international` | 布尔 | 是否为国际服账号，默认为 `false` |

曲目资源放在包数据目录中，包含 `song_info.json`（曲目信息）、`illustration/`（曲目封面）与 `resource_version.txt`（已下载资源版本号）。定时任务每小时检查 1 次资源版本，更新失败仅记录警告日志并等待下一周期重试。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-phigros" />

外部接口地址：

- **云存档**：国服 `https://rak3ffdi.cloud.tds1.tapapis.cn`，国际服 `https://kviehlel.cloud.ap-sg.tapapis.com`。
- **TapTap 登录**：`https://accounts.tapapis.cn` 与 `https://open.tapapis.cn`。
- **曲目资源**：`https://raw.githubusercontent.com/7aGiven/Phigros_Resource` 的 `info` 分支与 `illustrationLowRes` 分支。
