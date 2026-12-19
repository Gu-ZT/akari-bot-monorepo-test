---
order: 22
---

# database

仅在开发模式下加载，供超级用户直接检查表结构与执行 SQL，用于调试与排查故障。

## 表结构与 SQL 查询

### `database model`

<CommandUsage usage="database model" permission="superuser" :aliases="['db model']" />

列出 core 与各模块注册的数据表名。

### `database field`

<CommandUsage usage="database field <model> [--legacy]" :params="['model=数据表名']" permission="superuser" :options="[{flag: '--legacy', desc: '强制使用文本模式'}]" :aliases="['db field']" />

查看指定数据表中各字段的名称、类型与是否允许为空。数据表不存在时返回未找到提示。

### `database exec`

<CommandUsage usage="database exec <sql> [-p <page>] [--legacy]" :params="['sql=要执行的 SQL 语句', 'page=结果页码，每页 10 行']" permission="superuser" :options="[{flag: '-p', desc: '指定页码，每页 10 行'}, {flag: '--legacy', desc: '强制使用文本模式'}]" :aliases="['db exec']" />

执行 SQL 语句。`SELECT` 查询按每页 10 行分页展示（页码越界时自动取最接近的有效页码），其他语句直接执行并返回受影响行数。

`field` 与 `exec` 的查询结果默认渲染为图片表格，平台不支持图片或指定 `--legacy` 时改用文本表格输出。
