---
order: 22
---

# database

此模块用于在开发模式下直接操作数据库以辅助调试与排查故障，常规模式下不加载。模块级权限为超级用户。

## 表结构与 SQL 查询

### `database model`

<CommandUsage usage="database model" permission="superuser" :aliases="['db model']" />

此命令用于列出 core 与各模块注册的数据表名。

### `database field`

<CommandUsage usage="database field <model> [--legacy]" :params="['model=数据表名']" permission="superuser" :options="[{flag: '--legacy', desc: '强制使用文本模式'}]" :aliases="['db field']" />

此命令用于列出指定数据表中每个字段的名称、类型以及是否允许为空。

查询结果默认渲染为图片表格。平台不支持图片或指定 `--legacy` 时，以文本表格形式展示。数据表名不存在时，机器人会返回未找到该数据表的提示。

### `database exec`

<CommandUsage usage="database exec <sql> [-p <page>] [--legacy]" :params="['sql=要执行的 SQL 语句', 'page=结果页码，每页 10 行']" permission="superuser" :options="[{flag: '-p', desc: '指定页码，每页 10 行'}, {flag: '--legacy', desc: '强制使用文本模式'}]" :aliases="['db exec']" />

此命令用于执行 SQL 语句。`SELECT` 查询按每页 10 行展示，页码超出范围时使用最接近的有效页码。其他语句直接执行并返回受影响的行数。

查询结果默认渲染为图片表格。平台不支持图片或指定 `--legacy` 时，以文本表格形式展示。
