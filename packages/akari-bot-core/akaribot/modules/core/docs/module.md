---
order: 12
---

# module

查看模块清单，并控制模块在当前场景的启用状态以及全局加载状态。权限与作用域按子命令区分：

| 命令 | 作用域 | 权限 | 用途 |
| --- | --- | --- | --- |
| `module list` | 当前平台 | 公开 | 列出可用模块与启用状态 |
| `module enable` | 当前场景 | 场景管理员 | 启用指定模块 |
| `module enable all` | 当前场景 | 场景管理员 | 启用全部可启用模块 |
| `module disable` | 当前场景 | 场景管理员 | 停用指定模块 |
| `module disable all` | 当前场景 | 场景管理员 | 停用全部可停用模块 |
| `module load` | 全局 | 超级用户 | 加载已卸载的模块 |
| `module reload` | 全局 | 超级用户 | 重新加载指定模块及依赖它的模块 |
| `module unload` | 全局 | 超级用户 | 卸载已加载的模块 |

## 查看与场景启用管理

### `module list`

<CommandUsage usage="module list [--legacy] [--img]" permission="public" :options="[{flag: '--legacy', desc: '强制使用文本模式'}, {flag: '--img', desc: '强制使用图片模式'}]" />

列出当前平台可用的模块及其启用状态，默认渲染为图片表格，指定 `--legacy` 时输出文本表格。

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

在当前场景启用 1 个或多个模块。

启用前会检查平台能力（正则、事件、RSS）与机器人权限，缺失时返回具体原因。若模块声明了推荐模块，随后询问是否一并启用。

<ChatExample
  :messages="[
    { role: 'user', text: '~module enable dice' },
    { role: 'bot', key: 'core.message.module.enable.success', params: { module: 'dice' } },
  ]"
/>

### `module enable all`

<CommandUsage usage="module enable all" permission="admin" :aliases="['enable all']" />

批量启用全部可启用的模块。基础模块、隐藏模块、仅超级用户授权使用的模块，以及平台不支持或缺少权限的模块会被跳过。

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

在当前场景停用 1 个或多个模块。基础模块不可停用，指定时会返回提示并保持原配置。

<ChatExample
  :messages="[
    { role: 'user', text: '~module disable dice' },
    { role: 'bot', key: 'core.message.module.disable.success', params: { module: 'dice' } },
  ]"
/>

### `module disable all`

<CommandUsage usage="module disable all" permission="admin" :aliases="['disable all']" />

批量停用全部可停用的模块，自动跳过基础模块、隐藏模块与仅超级用户授权使用的模块。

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

加载已卸载的模块，对全部场景生效。

<ChatExample
  :messages="[
    { role: 'user', text: '~module load dice' },
    { role: 'bot', key: 'core.message.module.load.success', params: { module: 'dice' } },
  ]"
/>

### `module reload`

<CommandUsage usage="module reload <module>..." :params="['module=要重载的模块名，可给出多个']" permission="superuser" :aliases="['reload']" />

重新加载指定模块，依赖该模块的其他模块也会一并重载。涉及额外模块时，执行前会列出范围并请求确认。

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

卸载已加载的模块，对全部场景生效。基础模块不可卸载。

<ChatExample
  :messages="[
    { role: 'user', text: '~module unload dice' },
    { role: 'bot', key: 'core.message.module.unload.success', params: { module: 'dice' } },
  ]"
/>
