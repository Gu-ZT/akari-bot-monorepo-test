---
title: 安装与开发
---

# captcha：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

使用以下命令安装此模块：

```bash
akaribot module add akari-bot-module-captcha
```

安装后，管理员需要在群聊中执行 <CommandInline command="module enable captcha" /> 启用模块。验证命令 <CommandInline command="captcha token" /> 声明为免启用命令，即使当前场景未启用此模块，用户也可以直接执行该命令。

## 配置项

<ModuleConfig />

是否使用表情题目，取决于 core 全局配置中的 `use_emote` 与当前会话数据中的 `use_emote`，仅当两者均启用时生效。若当前会话数据未设置该项，则默认按启用处理。

## 权限与平台能力

`captcha` 是事件模块，入群验证仅在 `QQBot` 群聊中生效，并要求平台支持读取全部消息。机器人需要具备以下平台权限：

- `can_send_messages`：回复命令与发送交互消息。
- `can_send_proactive_messages`：主动发送入群验证与提醒消息。
- `can_manage_members`：在验证失败或超时后移出成员。
- `can_restrict_members`：禁止新入群成员发言，并在验证通过后解除限制。

禁止发言、发送消息等平台操作均在 Union 变更锁之外执行。

发送验证消息失败时，机器人会立即尝试解除禁止发言。解除成功后，验证记录会标记为 `error`。若禁止发言或解除禁止发言失败，验证记录会保留 `failed` 状态，便于管理员后续清理。

## 数据表

<ModuleData :list="false" />

模块使用的数据表说明如下：

| 表 | 内容 |
| --- | --- |
| `module_captcha_challenge` | 验证记录，包含令牌、答案、选项、状态（`preparing`、`pending`、`failed`、`timeout`、`kicked`、`verified`、`error`）、提醒阶段（`reminder_stage`）、平台 ID 与 Union ID |
| `module_captcha_trust` | 已通过验证的成员与场景组合，以 2 个 Union ID 的组合作为唯一约束 |

`preparing`、`pending`、`failed` 与 `timeout` 视为未完成状态。存在未完成的验证记录时，机器人会拒绝删除对应的场景或用户 Union。解绑场景或用户时，机器人会将未完成记录重新关联至新 Union。

模块注册了每 60 秒执行 1 次的定时任务，用于发送分阶段提醒并处理超时记录。数据库结构变更通过 `migrations/` 下的迁移脚本执行。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-captcha" />

此模块全程在本机运行，表情模式使用 `akari-bot-assets-emotes` 资源包中的 `captcha_held` 素材。
