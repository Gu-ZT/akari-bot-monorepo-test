---
order: 33
submenu: 钩子
---

# tos

此服务条款（ToS）Hook 基于令牌桶算法限制命令与正则表达式的调用频率。超出限制后，机器人会临时封禁该发送者。

说明：

- `enable_tos` 控制总开关，`tos_warning_counts` 设定触发封禁的警告次数上限，`tos_temp_ban_time` 控制临时封禁时长，`report_targets` 指定违规上报目标。
- 此 Hook 在 `COMMAND_BEFORE_PARSE` 与 `REGEX_BEFORE_EXECUTE` 阶段计数，并在 `COMMAND_PREPARE` 与 `REGEX_PREPARE` 阶段检查发送者是否处于临时封禁状态。
- 此 Hook 在 `EXECUTION_ERROR` 阶段捕获 `AbuseWarning`，警告累计超过上限后自动施加临时封禁。
- 此 Hook 注册了供 `abuse` 等模块调用的带名称的 Hook，包括 `check_temp_ban`（查询临时封禁状态）、`remove_temp_ban`（解除临时封禁）、`report`（上报违规）与 `warning_counts`（读取警告计数）。
