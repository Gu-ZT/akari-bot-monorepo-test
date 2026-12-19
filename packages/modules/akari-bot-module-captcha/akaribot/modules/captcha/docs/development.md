---
title: 安装与开发
---

# captcha：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

执行以下命令安装：

```bash
akaribot module add akari-bot-module-captcha
```

在群聊中执行 <CommandInline command="module enable captcha" /> 后生效。验证命令 <CommandInline command="captcha token" /> 属于免启用命令，未启用模块的场景也可直接调用。

## 配置项

<ModuleConfig />

表情题目仅在 core 全局配置 `use_emote` 与当前会话数据 `use_emote` 同时开启时启用。会话数据未设置该键时默认视为开启。

## 权限与平台能力

`captcha` 为事件模块，入群验证仅在 `QQBot` 群聊中运行，且平台需支持读取全部消息。机器人需要 4 项平台权限：

- `can_send_messages`：回复命令与发送交互消息。
- `can_send_proactive_messages`：主动发送入群验证与提醒消息。
- `can_manage_members`：在验证失败或超时后移出成员。
- `can_restrict_members`：禁止新入群成员发言，并在验证通过后解除限制。

禁止发言和发送消息等平台操作均在 Union 变更锁之外执行。

若验证消息发送失败，机器人会立即尝试解除禁止发言。解除成功后验证记录标为 `error`。禁止发言或解除限制本身失败时，记录保留为 `failed`，供管理员后续清理。

## 数据表

<ModuleData :list="false" />

模块维护以下 2 张数据表：

| 表 | 内容 |
| --- | --- |
| `module_captcha_challenge` | 验证记录，包含令牌、答案、选项、状态（`preparing`、`pending`、`failed`、`timeout`、`kicked`、`verified`、`error`）、提醒阶段（`reminder_stage`）、平台 ID 与 Union ID |
| `module_captcha_trust` | 已通过验证的成员与场景组合，以 2 个 Union ID 的组合作为唯一约束 |

`preparing`、`pending`、`failed` 与 `timeout` 视为未完成状态。存在未完成记录时，系统会拒绝删除对应的场景或用户 Union。解绑场景或用户时，未完成记录会重新关联至新 Union。

模块注册了每 60 秒运行 1 次的定时任务，负责分阶段提醒与超时处理。数据库结构变更通过 `migrations/` 下的迁移脚本执行。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-captcha" />

所有校验逻辑都在本机完成。表情模式读取 `akari-bot-assets-emotes` 资源包中的 `captcha_held` 素材。
