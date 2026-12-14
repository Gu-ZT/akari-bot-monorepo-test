---
order: 23
---

# eval

此模块可以执行 Python 表达式，仅在开发模式下加载。模块级权限为超级用户。

## 命令

### `eval`

<CommandUsage usage="eval <expr>" :params="['expr=要执行的 Python 表达式']" permission="superuser" />

此命令在包含 `msg` 与 `Bot` 的命名空间中执行表达式，结果以纯文本返回且不经过敏感内容检查。

表达式抛出异常时，该异常会被包装为 `NoReportException` 后回显，不进入错误上报流程。
