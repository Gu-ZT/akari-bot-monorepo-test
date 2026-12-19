---
order: 11
---

# mute

切换当前场景的禁止发言状态，需要场景管理员权限。

## 命令

### `mute`

<CommandUsage usage="mute" permission="admin" />

禁止发言期间，除 <CommandInline command="mute" /> 外的命令与正则表达式均不执行，发往该场景的主动推送也会被阻止。再次执行同一命令即可恢复。

<ChatExample
  :messages="[
    { role: 'user', text: '~mute' },
    { role: 'bot', key: 'core.message.mute.enable' },
    { role: 'user', text: '~mute' },
    { role: 'bot', key: 'core.message.mute.disable' },
  ]"
/>
