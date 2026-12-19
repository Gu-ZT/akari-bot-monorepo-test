---
order: 35
submenu: 钩子
---

# telemetry

此 Hook 注册在 `EXECUTION_FINISHED` 与 `FINISHED` 2 个阶段，用于统计命令执行与消息解析的次数。

说明：

- 每次执行命令或匹配正则表达式时，`Info.command_parsed` 加 1。
- 每条消息解析结束时，`Info.message_parsed` 加 1。
- 若 `enable_analytics` 已启用，此 Hook 同时向 `analytics_data` 数据表写入记录，保存场景、发送者、命令、模块和模块类型。
- 若数据表写入失败，此 Hook 仅记录日志，命令仍然正常结束。

若 `enable_analytics` 已停用，此 Hook 跳过数据表写入，进程内计数继续累加。
