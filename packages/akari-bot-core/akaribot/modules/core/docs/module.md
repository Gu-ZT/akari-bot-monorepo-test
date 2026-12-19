---
order: 12
---

# module

此模块用于查看模块清单，以及控制模块的场景内启用、停用与全局加载。

权限按子命令区分，其中 `list` 对所有用户开放，`enable` 与 `disable` 需要场景管理员权限，`load`、`reload` 与 `unload` 需要超级用户权限。

## 查看与场景启用管理

### `module list`

<CommandUsage usage="module list [--legacy] [--img]" permission="public" :options="[{flag: '--legacy', desc: '强制使用文本模式'}, {flag: '--img', desc: '强制使用图片模式'}]" />

此命令列出当前平台可用的模块及其启用状态。默认以图片表格呈现，指定 `--legacy` 时使用文本表格呈现。

<ChatExample
  :messages="[
    { role: 'user', text: '~module list --legacy' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.help.legacy.availables' },
        '🔐 arcaea | 🔐 cytoid | 🔐 dice | 🔐 hitokoto',
        { key: 'core.message.help.detail', params: { cmd: '~help ' } },
      ],
    },
  ]"
/>

### `module enable`

<CommandUsage usage="module enable <module>..." :params="['module=要启用的模块名，可给出多个']" permission="admin" :aliases="['enable']" />

此命令在当前场景中启用指定模块，一次可以指定多个模块名称。

启用前，命令检查平台能力（正则、事件、RSS）与机器人权限。平台能力或机器人权限缺失时，命令会提示具体原因。如果模块声明了推荐模块，命令随后询问是否一并启用。

<ChatExample
  :messages="[
    { role: 'user', text: '~module enable dice' },
    { role: 'bot', key: 'core.message.module.enable.success', params: { module: 'dice' } },
  ]"
/>

### `module enable all`

<CommandUsage usage="module enable all" permission="admin" :aliases="['enable all']" />

此命令启用全部可启用的模块。基础模块、隐藏模块、仅超级用户授权使用的模块，以及当前平台不支持或缺少机器人权限的模块会被跳过。

<ChatExample
  :messages="[
    { role: 'user', text: '~module enable all' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.module.enable.success', params: { module: 'arcaea' } },
        { key: 'core.message.module.enable.success', params: { module: 'dice' } },
        { key: 'core.message.module.enable.success', params: { module: 'hitokoto' } },
      ],
    },
  ]"
/>

### `module disable`

<CommandUsage usage="module disable <module>..." :params="['module=要停用的模块名，可给出多个']" permission="admin" :aliases="['disable']" />

此命令在当前场景中停用指定模块。基础模块不可停用，指定基础模块时命令会返回不可停用的提示，并保留当前场景配置。

<ChatExample
  :messages="[
    { role: 'user', text: '~module disable dice' },
    { role: 'bot', key: 'core.message.module.disable.success', params: { module: 'dice' } },
  ]"
/>

### `module disable all`

<CommandUsage usage="module disable all" permission="admin" :aliases="['disable all']" />

此命令停用全部可停用的模块。基础模块、隐藏模块以及仅超级用户授权使用的模块会被跳过。

<ChatExample
  :messages="[
    { role: 'user', text: '~module disable all' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.module.disable.success', params: { module: 'arcaea' } },
        { key: 'core.message.module.disable.success', params: { module: 'dice' } },
        { key: 'core.message.module.disable.success', params: { module: 'hitokoto' } },
      ],
    },
  ]"
/>

## 全局加载管理

### `module load`

<CommandUsage usage="module load <module>..." :params="['module=要加载的模块名，可给出多个']" permission="superuser" :aliases="['load']" />

此命令加载已卸载的模块，对所有场景生效。

<ChatExample
  :messages="[
    { role: 'user', text: '~module load dice' },
    { role: 'bot', key: 'core.message.module.load.success', params: { module: 'dice' } },
  ]"
/>

### `module reload`

<CommandUsage usage="module reload <module>..." :params="['module=要重载的模块名，可给出多个']" permission="superuser" :aliases="['reload']" />

此命令用于重新加载指定模块，依赖该模块的其他模块会一并重新加载。重新加载范围超出指定模块时，此命令会在执行前列出范围并请求确认。

<ChatExample
  :messages="[
    { role: 'user', text: '~module reload dice' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.module.reload.success', params: { module: 'dice' } },
        { key: 'core.message.module.reload.no_more' },
      ],
    },
  ]"
/>

### `module unload`

<CommandUsage usage="module unload <module>..." :params="['module=要卸载的模块名，可给出多个']" permission="superuser" :aliases="['unload']" />

此命令卸载已加载的模块，对所有场景生效。基础模块不可卸载。

<ChatExample
  :messages="[
    { role: 'user', text: '~module unload dice' },
    { role: 'bot', key: 'core.message.module.unload.success', params: { module: 'dice' } },
  ]"
/>
