---
order: 1
---

# 内置模块

`akaribot.modules.core` 随 `akari-bot-core` 一并分发，提供基础帮助、账号绑定、场景管理、超级用户运维与消息解析钩子。

## 阅读指引

- **普通群成员**：建议先阅读 [`help`](help.md)（查看可用模块）、[`setup`](setup.md)（个人域开关）与 [`bind`](bind.md)（跨平台合并账号数据）。
- **群聊与频道管理员**：重点阅读 [`module`](module.md)（启用与停用模块）、[`admin`](admin.md)（场景管理员与封禁）、[`setup`](setup.md)（前缀、语言、别名与冷却）与 [`mute`](mute.md)。
- **实例维护者与超级用户**：查阅下方的超级用户运维命令与解析钩子，配合[权限模型](../../../core/docs/permissions.md)使用。

## 常用命令（所有用户）

| 模块 | 用途 |
| --- | --- |
| [`help`](help.md) | 列出当前场景可用模块与命令帮助 |
| [`about`](about.md) | 机器人简介、版本、制作人员与运行状态 |
| [`setup`](setup.md) | 个人域偏好与场景域设置（前缀、语言、别名、时区、冷却） |
| [`bind`](bind.md) | 跨平台用户组与场景组绑定、消息通道去重 |
| [`merge`](merge.md) | 绑定码快捷入口（`bind` 别名） |
| [`petal`](petal.md) | 跨平台花瓣积分、签到、转账与红包 |

## 场景管理（管理员）

| 模块 | 用途 |
| --- | --- |
| [`module`](module.md) | 场景内启用与停用模块，以及超级用户全局加载、重新加载与卸载 |
| [`admin`](admin.md) | 场景自定义管理员、场景封禁名单与退出群聊 |
| [`mute`](mute.md) | 在当前场景禁止机器人发言或恢复回复 |

## 超级用户运维

| 类别 | 模块 |
| --- | --- |
| 权限与风控 | [`superuser`](superuser.md)、[`auth`](auth.md)、[`abuse`](abuse.md)、[`url-audit`](url-audit.md) |
| 配置与数据 | [`config`](config.md)、[`set`](set.md)、[`database`](database.md)、[`purge`](purge.md) |
| 消息与调试 | [`echo`](echo.md)、[`say`](say.md)、[`post`](post.md)、[`post-whitelist`](post-whitelist.md)、[`eval`](eval.md)、[`raise`](raise.md) |
| 运行与更新 | [`restart`](restart.md)、[`update`](update.md)、[`update-restart`](update-restart.md)、[`jobqueue`](jobqueue.md)、[`features`](features.md)、[`analytics`](analytics.md)、[`webrender`](webrender.md) |

## 内置钩子

内置解析与策略钩子位于侧边栏“钩子”分组：

- **路由与策略**：[`parser_policies`](parser_policies.md)、[`parser_routing`](parser_routing.md)、[`retired_policy`](retired_policy.md)
- **错误与提示**：[`parser_errors`](parser_errors.md)、[`typo`](typo.md)
- **合规与统计**：[`tos`](tos.md)、[`telemetry`](telemetry.md)

## 相关文档

- [核心运行时概览](../../../core/docs/index.md)
- [权限模型](../../../core/docs/permissions.md)
- [配置系统](../../../core/docs/config.md)
