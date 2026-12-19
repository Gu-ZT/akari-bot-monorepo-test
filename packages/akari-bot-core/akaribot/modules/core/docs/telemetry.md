---
order: 35
submenu: 钩子
---

# telemetry

此 Hook 注册在 `EXECUTION_FINISHED` 与 `FINISHED` 2 个阶段，用于统计命令执行与消息解析的次数。

说明：

- 每次执行命令或匹配正则表达式时，`Info.command_parsed` 加 1。
- 每条消息解析结束时，`Info.message_parsed` 加 1。
- `enable_analytics` 启用时，同步向 `analytics_data` 数据表写入记录（场景、发送者、命令、模块和模块类型）。停用时跳过写入，进程内计数继续累加。
- 数据表写入失败时仅记录日志，命令正常结束。
