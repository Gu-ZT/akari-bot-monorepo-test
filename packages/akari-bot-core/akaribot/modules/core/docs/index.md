---
order: 1
---

# 内置模块

`akaribot.modules.core` 随 `akari-bot-core` 一并分发，提供基础帮助、账号绑定、场景管理、超级用户运维与消息解析钩子。

## 阅读指引

- **普通群成员**：建议先阅读 [`help`](help.md)（查看可用模块）、[`setup`](setup.md)（个人域开关）与 [`bind`](bind.md)（跨平台合并账号数据）。
- **群聊与频道管理员**：重点阅读 [`module`](module.md)（启用与停用模块）、[`admin`](admin.md)（场景管理员与封禁）、[`setup`](setup.md)（前缀、语言、别名与冷却）与 [`mute`](mute.md)。
- **实例维护者与超级用户**：查阅下方的超级用户运维命令与解析钩子，配合[权限模型](../../../core/docs/permissions.md)使用。

## 内置模块与钩子目录

核心包当前内置 <DocMetric name="builtin_modules" /> 项模块与钩子，涵盖日常命令、场景管理、超级用户运维与消息解析钩子。完整清单如下：

<PackageCatalog group="builtin" />

## 相关文档

- [核心运行时概览](../../../core/docs/index.md)
- [权限模型](../../../core/docs/permissions.md)
- [配置系统](../../../core/docs/config.md)
