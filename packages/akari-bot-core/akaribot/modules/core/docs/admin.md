---
order: 10
---

# admin

此模块用于管理当前场景的管理员名单与封禁名单，以及使机器人退出群聊。模块级权限为场景管理员。

## 场景管理员

### `admin add`

<CommandUsage usage="admin add <user>" :params="['user=带平台前缀的用户完整 ID']" permission="admin" />

此命令将用户加入当前场景的机器人管理员名单。`<user>` 需要包含平台前缀（例如 `QQ|284719305`），缺少前缀时机器人会提示先使用 <CommandInline command="bind whoami" /> 查询。

平台原生管理员与已在名单中的用户无需重复添加。

<ChatExample
  :messages="[
    { role: 'user', text: '~admin add QQ|284719305' },
    { role: 'bot', key: 'core.message.admin.add.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

### `admin remove`

<CommandUsage usage="admin remove <user>" :params="['user=带平台前缀的用户完整 ID']" permission="admin" />

此命令将用户移出当前场景的机器人管理员名单。移除自身时，机器人会要求输入确认内容，仅在确认后才移除。平台原生管理员无法通过此命令移除。

<ChatExample
  :messages="[
    { role: 'user', text: '~admin remove QQ|284719305' },
    { role: 'bot', key: 'core.message.admin.remove.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

### `admin list`

<CommandUsage usage="admin list" permission="admin" />

此命令列出当前场景的管理员。名单按用户记录，展示时展开为该用户绑定的平台账号，一行对应一个用户。

<ChatExample
  :messages="[
    { role: 'user', text: '~admin list' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.admin.list' },
        'QQ|284719305',
      ],
    },
  ]"
/>

## 封禁与退出群聊

### `admin ban`

<CommandUsage usage="admin ban <user>" :params="['user=带平台前缀的用户完整 ID']" permission="admin" :aliases="['ban']" />

此命令禁止指定用户在当前场景使用机器人，发送者自身无法被封禁。封禁记录按用户保存，同一用户绑定的其他平台账号一并受限。

<ChatExample
  :messages="[
    { role: 'user', text: '~admin ban QQ|284719305' },
    { role: 'bot', key: 'core.message.admin.ban.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

### `admin unban`

<CommandUsage usage="admin unban <user>" :params="['user=带平台前缀的用户完整 ID']" permission="admin" :aliases="['unban']" />

此命令用于解除对用户的封禁。

<ChatExample
  :messages="[
    { role: 'user', text: '~admin unban QQ|284719305' },
    { role: 'bot', key: 'core.message.admin.unban.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

### `admin ban list`

<CommandUsage usage="admin ban list" permission="admin" :aliases="['ban list']" />

此命令列出当前场景被封禁的用户。名单按用户记录，展示时展开为该用户绑定的平台账号。

<ChatExample
  :messages="[
    { role: 'user', text: '~admin ban list' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.admin.ban.list' },
        'QQ|284719305',
      ],
    },
  ]"
/>

### `admin leave`

<CommandUsage usage="admin leave" permission="admin" platforms="QQ 群聊" :aliases="['leave', 'dismiss']" />

此命令仅在 QQ 群聊场景中可用，用于使机器人退出当前群聊，执行前需要你确认。

<ChatExample
  :messages="[
    { role: 'user', text: '~admin leave' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.confirm' },
        { key: 'core.message.admin.leave.confirm' },
      ],
    },
    { role: 'user', text: '是' },
    { role: 'bot', key: 'core.message.admin.leave.success' },
  ]"
/>
