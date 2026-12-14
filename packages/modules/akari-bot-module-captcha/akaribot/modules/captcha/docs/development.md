---
title: 安装与开发
---

# captcha：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-captcha
```

安装后，管理员需要在群聊中执行 `module enable captcha` 启用模块。验证命令 `captcha token` 声明为免启用命令。即使当前场景未启用此模块，用户也可以直接执行该命令。

## 配置项

<ModuleConfig />

是否使用表情题目，取决于 core 的 `use_emote` 与会话数据的 `use_emote`。若会话未配置该项，则默认按启用处理。

## 权限与平台能力

`captcha` 是事件模块，仅在 `QQBot` 群聊中生效，并要求平台可以读取全部消息。机器人需要具备以下四项平台权限：

- `can_send_messages` / `can_send_proactive_messages`：回复与主动发送验证消息。
- `can_manage_members` / `can_restrict_members`：管理与禁言新入群成员。

禁言、发送消息等平台操作在 Union 变更锁之外执行。解除禁言失败时，验证记录保留 `failed` 状态，便于管理员清理。发送验证消息失败时，机器人会立即尝试解除禁言，并在成功后将该验证记录标记为 `error`。

## 数据表

<ModuleData tables="module_captcha_challenge,module_captcha_trust" :list="false" />

| 表 | 内容 |
| --- | --- |
| `module_captcha_challenge` | 验证记录，包含令牌、答案、选项、状态（`preparing`、`pending`、`failed`、`verified`、`error`）、平台 ID 与 Union ID |
| `module_captcha_trust` | 已通过验证的成员与场景组合，以两个 Union ID 的组合作为唯一约束 |

`preparing`、`pending` 与 `failed` 视为未完成状态。存在未完成的验证记录时，机器人会拒绝解绑对应的场景或用户。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-captcha" />

依赖表情包中的 `captcha_held` 素材，不使用外部网络服务。
