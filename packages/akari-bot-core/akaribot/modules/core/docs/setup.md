---
order: 21
---

# setup

查看与修改机器人的运行设置，按生效范围分为**场景域**与**个人域**。场景域影响当前群聊或频道的所有成员，修改通常需要场景管理员权限。个人域仅影响你本人，所有用户均可自行调整。

发送 <CommandInline command="setup list" /> 可直接查看当前全部设置项与可修改入口。

| 域 | 命令 | 权限 | 用途 |
| --- | --- | --- | --- |
| 个人 | `setup typing` | 公开 | “正在输入”状态提示（默认启用） |
| 个人 | `setup check` | 公开 | 命令拼写检查（默认启用） |
| 个人 | `setup markdown` | 公开 | Markdown 渲染开关 |
| 个人 | `setup dark` | 公开 | 深色模式开关 |
| 个人 | `setup timezone` | 公开 | 个人显示时区偏移（覆盖场景时区） |
| 场景 | `setup list` | 公开 | 展示场景域或个人域设置面板 |
| 场景 | `setup prefix list` | 公开 | 列出默认前缀与自定义前缀 |
| 场景 | `setup prefix add` / `remove` / `reset` | 场景管理员 | 管理场景自定义命令前缀 |
| 场景 | `setup locale` | 公开（修改需要管理员） | 查看可用语言或切换场景语言 |
| 场景 | `setup locale reload` | 超级用户 | 重新加载语言文件 |
| 场景 | `setup alias list` | 公开 | 列出场景自定义命令别名 |
| 场景 | `setup alias add` / `remove` / `reset` | 场景管理员 | 管理场景自定义命令别名 |
| 场景 | `setup timeoffset` | 场景管理员 | 设置场景时区偏移（-12 至 +14 小时） |
| 场景 | `setup cooldown` | 场景管理员 | 设置场景全局或单模块冷却秒数 |
| 场景 | `setup invalid-module-prompt` | 场景管理员 | 未知模块提示开关 |
| 场景 | `setup sign` | 场景管理员 | 签到开关（仅 `enable_petal` 启用时注册） |
| 场景 | `setup emote` | 场景管理员 | 表情开关（仅 `use_emote` 启用时注册） |

## 个人域设置

以下开关保存在个人域，仅影响你本人。

### `setup typing`

<CommandUsage usage="setup typing (true|false)" :params="['true|false=启用或停用输入状态提示']" permission="public" :aliases="['toggle typing']" />

控制“正在输入”状态提示，默认启用。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup typing false' },
    { role: 'bot', key: 'core.message.setup.typing.disable' },
  ]"
/>

### `setup check`

<CommandUsage usage="setup check (true|false)" :params="['true|false=启用或停用命令拼写检查']" permission="public" :aliases="['toggle check']" />

控制命令拼写检查，默认启用。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup check false' },
    { role: 'bot', key: 'core.message.setup.check.disable' },
  ]"
/>

### `setup markdown`

<CommandUsage usage="setup markdown (true|false)" :params="['true|false=启用或停用 Markdown 渲染']" permission="public" :aliases="['toggle markdown']" />

控制 Markdown 渲染。平台不支持时保持原有设置并提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup markdown true' },
    { role: 'bot', key: 'core.message.setup.markdown.unsupported' },
  ]"
/>

### `setup dark`

<CommandUsage usage="setup dark (true|false)" :params="['true|false=启用或停用深色模式']" permission="public" :aliases="['toggle dark']" />

切换深色模式。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup dark true' },
    { role: 'bot', key: 'core.message.setup.dark.enable' },
  ]"
/>

## 场景域设置

### `setup list`

<CommandUsage :usage="['setup list', 'setup list target', 'setup list sender']" permission="public" :aliases="['toggle list']" />

打开设置面板。省略域参数时同时列出场景域与个人域。场景域的修改入口仅向场景管理员显示，个人域对所有用户开放。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~setup list' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.setup.list.target' },
        {
          parts: [
            { key: 'core.message.setup.list.row', params: { name: { key: 'core.message.setup.list.item.locale' }, value: { key: 'language' } } },
            ' ',
            { key: 'core.message.setup.list.action.modify' },
            '（~setup locale zh_cn）',
          ],
        },
        {
          parts: [
            { key: 'core.message.setup.list.row', params: { name: { key: 'core.message.setup.list.item.mute' }, value: { key: 'core.message.setup.list.value.off' } } },
            ' ',
            { key: 'core.message.setup.list.action.on' },
            '（~mute）',
          ],
        },
      ],
    },
  ]"
/>

### `setup prefix list`

<CommandUsage usage="setup prefix list" permission="public" :aliases="['prefix list', 'toggle prefix list']" />

列出默认命令前缀与当前场景的自定义前缀。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup prefix list' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.setup.prefix.list.default', params: { prefixes: '~, ～' } },
        { key: 'core.message.setup.prefix.list.custom.none' },
      ],
    },
  ]"
/>

### `setup prefix add`

<CommandUsage usage="setup prefix add <prefix>" :params="['prefix=要添加的命令前缀']" permission="admin" :aliases="['prefix add', 'toggle prefix add']" />

为当前场景添加命令前缀。前缀已存在时返回重复提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup prefix add !' },
    { role: 'bot', key: 'core.message.setup.prefix.add.success', params: { prefix: '!' } },
  ]"
/>

### `setup prefix remove`

<CommandUsage usage="setup prefix remove <prefix>" :params="['prefix=要移除的命令前缀']" permission="admin" :aliases="['prefix remove', 'toggle prefix remove']" />

移除当前场景的命令前缀。前缀不存在时提示未找到。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup prefix remove !' },
    { role: 'bot', key: 'core.message.setup.prefix.remove.success', params: { prefix: '!' } },
  ]"
/>

### `setup prefix reset`

<CommandUsage usage="setup prefix reset" permission="admin" :aliases="['prefix reset', 'toggle prefix reset']" />

清空当前场景的自定义命令前缀列表。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup prefix reset' },
    { role: 'bot', key: 'core.message.setup.prefix.reset' },
  ]"
/>

### `setup locale`

<CommandUsage :usage="['setup locale', 'setup locale [<lang>]']" :params="['lang=语言代码，如 zh_cn']" permission="public" :aliases="['locale', 'lang', 'toggle locale']" />

不带参数时列出可用语言与翻译进度，指定语言代码时切换当前场景语言（需要场景管理员权限）。传入不可用语言代码时返回可选列表。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup locale' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.setup.locale.prompt', params: { lang: { key: 'language' } } },
        { key: 'core.message.setup.locale.set.prompt', params: { cmd: '~setup locale ' } },
        { key: 'core.message.setup.locale.langlist', params: { langlist: '简体中文\n繁體中文\nEnglish\n日本語\n한국어' } },
      ],
    },
  ]"
/>

### `setup locale reload`

<CommandUsage usage="setup locale reload" permission="superuser" :aliases="['locale reload', 'lang reload', 'toggle locale reload']" />

重新加载语言文件。加载失败时返回错误提示，并列出出错的文件。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup locale reload' },
    { role: 'bot', key: 'message.success' },
  ]"
/>

### `setup alias list`

<CommandUsage usage="setup alias list [--legacy]" permission="public" :options="[{flag: '--legacy', desc: '强制使用文本模式'}]" :aliases="['alias list', 'toggle alias list']" />

列出场景自定义命令别名。结果默认渲染为图片表格，指定 `--legacy` 时以文本表格输出。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup alias list --legacy' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.alias.list' },
        'wk -> ~wiki',
      ],
    },
  ]"
/>

### `setup alias add`

<CommandUsage usage="setup alias add <alias> <command>" :params="['alias=自定义命令别名', 'command=替换文本，必须以命令前缀开头']" permission="admin" :aliases="['alias add', 'toggle alias add']" />

为当前场景添加命令别名。替换文本必须以命令前缀开头。

别名与替换文本都必须包含占位符（`${名称}`）之外的正文字符。格式不符或别名已存在时分别返回对应提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup alias add wk ~wiki' },
    { role: 'bot', key: 'core.message.alias.add.success', params: { alias: 'wk', command: '~wiki' } },
  ]"
/>

### `setup alias remove`

<CommandUsage usage="setup alias remove <alias>" :params="['alias=自定义命令别名']" permission="admin" :aliases="['alias remove', 'toggle alias remove']" />

移除当前场景的自定义命令别名。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup alias remove wk' },
    { role: 'bot', key: 'core.message.alias.remove.success', params: { alias: 'wk' } },
  ]"
/>

### `setup alias reset`

<CommandUsage usage="setup alias reset" permission="admin" :aliases="['alias reset', 'toggle alias reset']" />

清空当前场景的自定义命令别名列表。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup alias reset' },
    { role: 'bot', key: 'core.message.alias.reset.success' },
  ]"
/>

### `setup timeoffset`

<CommandUsage usage="setup timeoffset <offset>" :params="['offset=时区偏移，如 8、-5:30，reset 恢复默认值']" permission="admin" :aliases="['toggle timeoffset']" />

设置场景时区偏移，支持 `8`、`-5:30` 等格式，总偏移取值范围为 -12 到 +14 小时。写入时规范化为 `+8`、`-5:30` 形式，分钟达到 60 或超出范围时返回格式错误。

传入 `reset` 可清除场景偏移并恢复默认值。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~setup timeoffset 8' },
    { role: 'bot', key: 'core.message.setup.timeoffset.success', params: { offset: '+8' } },
  ]"
/>

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~setup timeoffset reset' },
    { role: 'bot', key: 'core.message.setup.timeoffset.reset' },
  ]"
/>

### `setup timezone`

<CommandUsage usage="setup timezone <offset>" :params="['offset=显示时区偏移，如 8、-5:30，reset 跟随场景时区']" permission="public" :aliases="['toggle timezone']" />

设置个人显示时区偏移（覆盖场景时区），格式与 `setup timeoffset` 相同。传入 `reset` 后恢复跟随场景时区。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup timezone +3' },
    { role: 'bot', key: 'core.message.setup.timezone.success', params: { offset: '+3' } },
  ]"
/>

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~setup timezone reset' },
    { role: 'bot', key: 'core.message.setup.timezone.reset' },
  ]"
/>

### `setup cooldown`

<CommandUsage usage="setup cooldown <cd> [-m <module>]" :params="['cd=正整数冷却秒数，或 off / 0 / reset', 'module=单独指定的模块名称或别名']" :options="[{flag: '-m <module>', desc: '仅针对指定模块设置或重置冷却'}]" permission="admin" :aliases="['toggle cooldown']" />

设置场景的命令冷却秒数，也可配合 `-m <module>` 为单个模块单独设置冷却覆盖。

- 传入正整数可设置场景全局或指定模块的冷却秒数，非正整数输入会返回格式错误提示。
- 传入 `off` 或 `0` 可停用冷却。配合 `-m` 时会覆盖并停用该模块的内置冷却。
- 传入 `reset` 可重置模块冷却覆盖。省略 `-m` 时重置全部模块的单独冷却设置。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~setup cooldown 5' },
    { role: 'bot', key: 'core.message.setup.cooldown.success', params: { time: 5 } },
    { role: 'user', text: '~setup cooldown 30 -m wordle' },
    { role: 'bot', key: 'core.message.setup.cooldown.command.success', params: { module: 'wordle', time: 30 } },
    { role: 'user', text: '~setup cooldown off' },
    { role: 'bot', key: 'core.message.setup.cooldown.off' },
  ]"
/>

### `setup invalid-module-prompt`

<CommandUsage usage="setup invalid-module-prompt (true|false)" :params="['true|false=启用或停用未知模块提示']" permission="admin" :aliases="['toggle invalid-module-prompt']" />

控制未匹配到模块时是否发送提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~setup invalid-module-prompt false' },
    { role: 'bot', key: 'core.message.setup.invalid-module-prompt.disable' },
  ]"
/>

### `setup sign`

<CommandUsage usage="setup sign (true|false)" :params="['true|false=启用或停用签到功能']" permission="admin" :aliases="['toggle sign']" />

仅在 `enable_petal` 为 `true` 时注册，控制当前场景是否允许每日签到（默认启用，供 `petal` 模块读取）。

### `setup emote`

<CommandUsage usage="setup emote (true|false)" :params="['true|false=启用或停用表情展示']" permission="admin" :aliases="['toggle emote']" />

仅在 `use_emote` 为 `true` 时注册，控制当前场景是否展示表情。

## 数据键

`setup` 与 `set` 写入的键存储在 Union 的 JSON 列中：

| 域 | 键 | 用途 |
| --- | --- | --- |
| 场景 | `command_prefix` | 自定义命令前缀 |
| 场景 | `command_alias` | 自定义命令别名 |
| 场景 | `cooldown_time` | 命令冷却秒数 |
| 场景 | `command_cooldowns` | 按模块单独设置的命令冷却秒数覆盖 |
| 场景 | `timezone_offset` | 时区偏移 |
| 场景 | `invalid_module_prompt` | 未知模块提示开关 |
| 场景 | `use_emote` | 表情开关 |
| 场景 | `petal_sign` | 签到开关 |
| 个人 | `typing_prompt` | 输入状态提示 |
| 个人 | `typo_check` | 拼写检查 |
| 个人 | `use_markdown` | Markdown 渲染 |
| 个人 | `dark_mode` | 深色模式 |
| 个人 | `timezone_offset` | 显示时区偏移 |
