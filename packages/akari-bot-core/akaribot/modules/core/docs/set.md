---
order: 16
---

# set

直接读写任意目标场景或用户的模块与数据，全模块需要超级用户权限。参数中的 ID 必须带平台前缀。目标场景尚无记录时，会先请求确认再创建。

| 命令 | 对象 | 用途 |
| --- | --- | --- |
| `set target module enable` | 场景模块 | 启用指定模块 |
| `set target module disable` | 场景模块 | 停用指定模块 |
| `set target module list` | 场景模块 | 列出已启用模块 |
| `set target data get` | 场景数据 | 读取单个键或全部键值 |
| `set target data edit` | 场景数据 | 写入键值（自动解析 JSON 与布尔值） |
| `set target data delete` | 场景数据 | 删除指定键 |
| `set sender data get` | 用户数据 | 读取单个键或全部键值 |
| `set sender data edit` | 用户数据 | 写入键值（解析规则与场景数据相同） |
| `set sender data delete` | 用户数据 | 删除指定键 |

## 场景模块管理

### `set target module enable`

<CommandUsage usage="set target module enable <target> <modules>..." :params="['target=带平台前缀的场景完整 ID', 'modules=要启用的模块名，可给出多个']" permission="superuser" />

为目标场景启用模块，自动忽略当前平台不可用的模块名称。指定名称均无效时返回失败提示。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~set target module enable QQ|Group|736194825 wiki' },
    { role: 'bot', key: 'core.message.set.module.enable.success', params: { modules: 'wiki' } },
  ]"
/>

### `set target module disable`

<CommandUsage usage="set target module disable <target> <modules>..." :params="['target=带平台前缀的场景完整 ID', 'modules=要停用的模块名，可给出多个']" permission="superuser" />

在目标场景停用模块，仅处理已启用的条目。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~set target module disable QQ|Group|736194825 wiki' },
    { role: 'bot', key: 'core.message.set.module.disable.success', params: { modules: 'wiki' } },
  ]"
/>

### `set target module list`

<CommandUsage usage="set target module list <target>" :params="['target=带平台前缀的场景完整 ID']" permission="superuser" />

按名称排序列出目标场景已启用的模块。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~set target module list QQ|Group|736194825' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.set.module.list' },
        'dice | wiki',
      ],
    },
  ]"
/>

## 场景数据管理

### `set target data get`

<CommandUsage usage="set target data get <target> [<k>]" :params="['target=带平台前缀的场景完整 ID', 'k=场景数据键名，省略时列出全部']" permission="superuser" />

读取场景数据。省略键名时输出全部键值对，指定键名时返回对应值。常见键包括 `command_prefix` 与 `cooldown_time`。

<ChatExample
  :messages="[
    { role: 'user', text: '~set target data get QQ|Group|736194825 cooldown_time' },
    { role: 'bot', text: '5' },
  ]"
/>

### `set target data edit`

<CommandUsage usage="set target data edit <target> <k> <v>" :params="['target=带平台前缀的场景完整 ID', 'k=场景数据键名', 'v=新值，JSON、布尔值或字符串']" permission="superuser" />

写入场景数据。`<v>` 为 `[...]` 或 `{...}` 时按 JSON 解析，`true` / `false` 存储为布尔值，其余均按字符串写入。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~set target data edit QQ|Group|736194825 cooldown_time 5' },
    { role: 'bot', key: 'core.message.set.option.edit.success', params: { k: 'cooldown_time', v: '5' } },
  ]"
/>

### `set target data delete`

<CommandUsage usage="set target data delete <target> <k>" :params="['target=带平台前缀的场景完整 ID', 'k=场景数据键名']" permission="superuser" />

删除指定的场景数据键。

<ChatExample
  :messages="[
    { role: 'user', text: '~set target data delete QQ|Group|736194825 cooldown_time' },
    { role: 'bot', key: 'message.success' },
  ]"
/>

## 用户数据管理

### `set sender data get`

<CommandUsage usage="set sender data get <user> [<k>]" :params="['user=带平台前缀的用户完整 ID', 'k=用户数据键名，省略时列出全部']" permission="superuser" />

读取用户数据。省略键名时输出全部键值对，指定键名时返回对应值。常见键包括 `typing_prompt` 与 `module_auth`。

<ChatExample
  :messages="[
    { role: 'user', text: '~set sender data get QQ|284719305 dark_mode' },
    { role: 'bot', text: 'True' },
  ]"
/>

### `set sender data edit`

<CommandUsage usage="set sender data edit <user> <k> <v>" :params="['user=带平台前缀的用户完整 ID', 'k=用户数据键名', 'v=新值，JSON、布尔值或字符串']" permission="superuser" />

写入用户数据，值解析规则与 <CommandInline command="set target data edit" /> 相同。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~set sender data edit QQ|284719305 dark_mode true' },
    { role: 'bot', key: 'core.message.set.option.edit.success', params: { k: 'dark_mode', v: 'True' } },
  ]"
/>

### `set sender data delete`

<CommandUsage usage="set sender data delete <user> <k>" :params="['user=带平台前缀的用户完整 ID', 'k=用户数据键名']" permission="superuser" />

删除指定的用户数据键。

<ChatExample
  :messages="[
    { role: 'user', text: '~set sender data delete QQ|284719305 dark_mode' },
    { role: 'bot', key: 'message.success' },
  ]"
/>
