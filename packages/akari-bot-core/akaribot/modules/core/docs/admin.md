---
order: 10
---

# admin

维护当前场景的管理员与封禁名单，并支持在 QQ 群聊中退出当前群聊。全模块需要场景管理员权限。

| 命令 | 平台 | 用途 |
| --- | --- | --- |
| `admin add` | 全部 | 添加场景管理员 |
| `admin remove` | 全部 | 移除场景管理员 |
| `admin list` | 全部 | 列出场景管理员 |
| `admin ban` | 全部 | 在当前场景封禁用户 |
| `admin unban` | 全部 | 解除场景封禁 |
| `admin ban list` | 全部 | 列出当前场景被封禁的用户 |
| `admin leave` | QQ 群聊 | 退出当前群聊 |

管理员与封禁名单均按用户记录，展示时展开为该用户绑定的平台账号，每行 1 个用户。

## 场景管理员

### `admin add`

<CommandUsage usage="admin add <user>" :params="['user=带平台前缀的用户完整 ID']" permission="admin" />

将指定用户加入当前场景的机器人管理员名单。`<user>` 必须带平台前缀（例如 `QQ|284719305`），缺少前缀时会提示先执行 <CommandInline command="bind whoami" /> 查询。

平台原生管理员与已在名单中的用户无需重复添加。

<ChatExample
  :messages="[
    { role: 'user', text: '~admin add QQ|284719305' },
    { role: 'bot', key: 'core.message.admin.add.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

### `admin remove`

<CommandUsage usage="admin remove <user>" :params="['user=带平台前缀的用户完整 ID']" permission="admin" />

将用户移出场景管理员名单。移除自身时需要输入确认内容，平台原生管理员无法通过此命令移除。

<ChatExample
  :messages="[
    { role: 'user', text: '~admin remove QQ|284719305' },
    { role: 'bot', key: 'core.message.admin.remove.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

### `admin list`

<CommandUsage usage="admin list" permission="admin" />

查看当前场景的管理员列表。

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

禁止指定用户在当前场景使用机器人，无法封禁发送者自身。同一用户绑定的其他平台账号一并受限。

<ChatExample
  :messages="[
    { role: 'user', text: '~admin ban QQ|284719305' },
    { role: 'bot', key: 'core.message.admin.ban.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

### `admin unban`

<CommandUsage usage="admin unban <user>" :params="['user=带平台前缀的用户完整 ID']" permission="admin" :aliases="['unban']" />

解除指定用户在当前场景的封禁。

<ChatExample
  :messages="[
    { role: 'user', text: '~admin unban QQ|284719305' },
    { role: 'bot', key: 'core.message.admin.unban.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

### `admin ban list`

<CommandUsage usage="admin ban list" permission="admin" :aliases="['ban list']" />

查看当前场景的封禁列表。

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

仅在 QQ 群聊中可用，使机器人退出当前群聊，执行前需要确认。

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
