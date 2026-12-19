---
order: 30
submenu: 钩子
---

# parser_policies

此模块用于注册消息入口的内置拦截与校验策略，各策略按入口顺序执行，同一入口中优先执行优先级数值较小的策略。

| 入口 | 优先级 | 行为 |
| --- | --- | --- |
| `SESSION_READY` | 10 | 丢弃 `ignored_sender`、同场景其他机器人、黑名单用户与被当前场景限制用户的消息 |
| `COMMAND_PREPARE` | 5 | 场景冷却，非管理员在 `cooldown_time` 内仅接收 1 次提示 |
| `COMMAND_PREPARE` | 30 | 模块匹配，检查权限、平台能力、场景启用状态与自动启用确认 |
| `COMMAND_ROUTE` | 20 | 禁止发言场景仅放行 `mute` |
| `COMMAND_BEFORE_EXECUTE` | 10 | 命令级权限校验 |
| `COMMAND_BEFORE_EXECUTE` | 100 | 执行锁被占用时提示“正在运行” |
| `REGEX_ROUTE` | 10 | 携带正则禁用前缀或处于禁止发言场景时跳过匹配，执行锁占用期间提及机器人时返回运行中提示 |
| `REGEX_PREPARE` | 5 / 15 | 正则权限与冷却 |
| `COMMAND_UNMATCHED` | 100 | 未匹配到命令时返回语法错误或模块未加载提示 |
| `OUTGOING_BEFORE_SEND` | 10 | 阻止发往禁止发言场景的主动推送 |

场景冷却状态保存在模块的运行时状态（`ModuleRuntime`）中。同版本热重载后，冷却状态仍然保留。管理员不受冷却限制。
