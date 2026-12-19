---
order: 23
---

# eval

在开发模式下执行 Python 表达式，全模块需要超级用户权限。

## 命令

### `eval`

<CommandUsage usage="eval <expr>" :params="['expr=要执行的 Python 表达式']" permission="superuser" />

在包含 `msg` 与 `Bot` 的命名空间中执行表达式，结果以纯文本返回并跳过敏感内容检查。

表达式抛出异常时，框架会将其包装为 `NoReportException` 并直接回显，跳过错误上报流程。
