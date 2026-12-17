---
order: 20
---

# config

此模块可以读取、写入和删除配置项。模块级权限为超级用户。

## 配置读写

### `config get`

<CommandUsage usage="config get <k> [<table_name>]" :params="['k=配置项键名', 'table_name=配置表名，省略时查主表']" permission="superuser" :aliases="['cfg get']" />

此命令用于读取配置项的值。省略配置表名时，此命令在 `config.toml` 的主配置表中查找。

<ChatExample
  :messages="[
    { role: 'user', text: '~config get auto_purge_crontab' },
    { role: 'bot', text: '0 0 * * *' },
  ]"
/>

### `config write`

<CommandUsage usage="config write <k> <v> [<table_name>] [-s]" :params="['k=配置项键名', 'v=配置值，按类型解析', 'table_name=配置表名，省略时写主表']" permission="superuser" :options="[{flag: '-s', desc: '是否为密钥配置项'}]" :aliases="['cfg write']" />

此命令用于写入配置项并按类型解析输入值。其中 `true` 与 `false` 转换为布尔值，数字转换为数值，`[...]` 按 JSON 解析为列表，其余内容按字符串写入。

指定 `-s` 时按密钥项处理，核心配置写入 `[secret]` 配置表，平台与模块配置写入对应的 `_secret` 配置表。

写入尚不存在的键会改变配置文件的结构，此时命令会在执行前要求确认。

<ChatExample
  :messages="[
    { role: 'user', text: '~config write enable_joke false' },
    { role: 'bot', key: 'message.success' },
  ]"
/>

### `config delete`

<CommandUsage usage="config delete <k> [<table_name>]" :params="['k=配置项键名', 'table_name=配置表名，省略时查主表']" permission="superuser" :aliases="['cfg delete']" />

此命令用于删除配置项，使其恢复为默认值。省略配置表名时，从主配置表中删除。

配置表名格式为 `bot_<平台>` 与 `module_<模块>`。配置处于只读状态时，直接写入会被 `CFGManager` 拒绝。

写入与删除操作在内部通过 `edit_write()` 与 `edit_delete()` 临时解锁后再提交。完整机制参见[配置](../../../core/docs/config.md)。

<ChatExample
  :messages="[
    { role: 'user', text: '~config delete enable_joke' },
    { role: 'bot', key: 'message.success' },
  ]"
/>
