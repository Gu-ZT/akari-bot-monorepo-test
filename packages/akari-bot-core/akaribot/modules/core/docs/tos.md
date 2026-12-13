---
order: 33
submenu: 钩子
---

# tos

此 Hook 基于令牌桶算法限制命令与正则表达式的调用频率。超出限制后，机器人将临时限制该发送者。

说明：

- **主要配置**：`enable_tos` 控制总开关，`tos_warning_counts` 设定触发封禁的警告次数上限，`tos_temp_ban_time` 控制临时限制时长（默认 300 秒），`report_targets` 指定违规上报目标。
- **拦截与计数**：在 `COMMAND_BEFORE_PARSE` 与 `REGEX_BEFORE_EXECUTE` 阶段计数，在 `COMMAND_PREPARE` 与 `REGEX_PREPARE` 阶段检查发送者是否处于临时限制状态。
- **异常触发**：`EXECUTION_ERROR` 捕获 `AbuseWarning`，累计超过上限后自动施加临时限制。
- **对外命名 Hook**（供 `abuse` 等模块调用）：`check_temp_ban`（查询封禁状态）、`remove_temp_ban`（解除临时封禁）、`report`（上报违规）与 `warning_counts`（读取警告计数）。
