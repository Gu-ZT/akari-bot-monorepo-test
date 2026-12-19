---
order: 16
---

# set

此模块可以直接修改目标场景或用户的数据。模块级权限为超级用户。

参数中的 ID 必须包含平台前缀。若目标场景不存在，机器人会先请求确认，确认通过后再创建记录。

## 场景模块管理

### `set target module enable`

<CommandUsage usage="set target module enable <target> <modules>..." :params="['target=带平台前缀的场景完整 ID', 'modules=要启用的模块名，可给出多个']" permission="superuser" />

此命令在目标场景启用模块。未包含在当前平台可用列表中的模块名称会被忽略。若指定的模块名称均无效，命令会返回失败提示信息。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~set target module enable QQ|Group|736194825 wiki' },
    { role: 'bot', key: 'core.message.set.module.enable.success', params: { modules: 'wiki' } },
  ]"
/>

### `set target module disable`

<CommandUsage usage="set target module disable <target> <modules>..." :params="['target=带平台前缀的场景完整 ID', 'modules=要停用的模块名，可给出多个']" permission="superuser" />

此命令在目标场景停用模块，仅处理该场景已启用的模块。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~set target module disable QQ|Group|736194825 wiki' },
    { role: 'bot', key: 'core.message.set.module.disable.success', params: { modules: 'wiki' } },
  ]"
/>

### `set target module list`

<CommandUsage usage="set target module list <target>" :params="['target=带平台前缀的场景完整 ID']" permission="superuser" />

此命令列出目标场景已启用的模块，并按照名称排序。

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

此命令读取场景数据。省略键名时列出全部键值对，指定键名时仅返回对应键的值。常见的场景数据键包括 `command_prefix` 与 `cooldown_time`。

<ChatExample
  :messages="[
    { role: 'user', text: '~set target data get QQ|Group|736194825 cooldown_time' },
    { role: 'bot', text: '5' },
  ]"
/>

### `set target data edit`

<CommandUsage usage="set target data edit <target> <k> <v>" :params="['target=带平台前缀的场景完整 ID', 'k=场景数据键名', 'v=新值，JSON、布尔值或字符串']" permission="superuser" />

此命令写入场景数据。传入值 `<v>` 为 `[...]` 或 `{...}` 时按照 JSON 解析。若值为 `true` 或 `false` 则存储为布尔值，其余情况均作为字符串写入。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~set target data edit QQ|Group|736194825 cooldown_time 5' },
    { role: 'bot', key: 'core.message.set.option.edit.success', params: { k: 'cooldown_time', v: '5' } },
  ]"
/>

### `set target data delete`

<CommandUsage usage="set target data delete <target> <k>" :params="['target=带平台前缀的场景完整 ID', 'k=场景数据键名']" permission="superuser" />

此命令删除指定的场景数据键。

<ChatExample
  :messages="[
    { role: 'user', text: '~set target data delete QQ|Group|736194825 cooldown_time' },
    { role: 'bot', key: 'message.success' },
  ]"
/>

## 用户数据管理

### `set sender data get`

<CommandUsage usage="set sender data get <user> [<k>]" :params="['user=带平台前缀的用户完整 ID', 'k=用户数据键名，省略时列出全部']" permission="superuser" />

此命令读取用户数据。省略键名时列出全部键值对，指定键名时仅返回对应键的值。常见的用户数据键包括 `typing_prompt` 与 `module_auth`。

<ChatExample
  :messages="[
    { role: 'user', text: '~set sender data get QQ|284719305 dark_mode' },
    { role: 'bot', text: 'True' },
  ]"
/>

### `set sender data edit`

<CommandUsage usage="set sender data edit <user> <k> <v>" :params="['user=带平台前缀的用户完整 ID', 'k=用户数据键名', 'v=新值，JSON、布尔值或字符串']" permission="superuser" />

此命令写入用户数据，值的解析规则与 <CommandInline command="set target data edit" /> 保持一致。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~set sender data edit QQ|284719305 dark_mode true' },
    { role: 'bot', key: 'core.message.set.option.edit.success', params: { k: 'dark_mode', v: 'True' } },
  ]"
/>

### `set sender data delete`

<CommandUsage usage="set sender data delete <user> <k>" :params="['user=带平台前缀的用户完整 ID', 'k=用户数据键名']" permission="superuser" />

此命令删除指定的用户数据键。

<ChatExample
  :messages="[
    { role: 'user', text: '~set sender data delete QQ|284719305 dark_mode' },
    { role: 'bot', key: 'message.success' },
  ]"
/>
