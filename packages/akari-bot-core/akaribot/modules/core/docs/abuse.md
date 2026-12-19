---
order: 15
---

# abuse

管理用户的警告次数、临时封禁、黑白名单与场景屏蔽，全模块需要超级用户权限。

| 命令 | 分类 | 权限 / 平台 | 用途 |
| --- | --- | --- | --- |
| `abuse check` | 警告 | 超级用户 | 查看警告次数、临时封禁与黑白名单状态 |
| `abuse warn` | 警告 | 超级用户 | 增加警告次数，超限后触发黑名单与临时封禁 |
| `abuse revoke` | 警告 | 超级用户 | 减少警告次数 |
| `abuse clear` | 警告 | 超级用户 | 清零警告次数 |
| `abuse untempban` | 警告 | 超级用户 | 解除临时封禁 |
| `abuse ban` / `unban` | 名单 | 超级用户 | 加入或移出黑名单 |
| `abuse trust` / `distrust` | 名单 | 超级用户 | 加入或移出白名单 |
| `abuse block` / `unblock` | 场景 | 超级用户 / QQ | 屏蔽或解除屏蔽指定场景 |

## 警告管理

### `abuse check`

<CommandUsage usage="abuse check <user>" :params="['user=带平台前缀的用户完整 ID']" permission="superuser" :aliases="['ae check']" />

查看指定用户的警告次数、临时封禁与黑白名单状态。数据库中尚无该用户的 Union 记录时，会先请求确认再创建。

<ChatExample
  :messages="[
    { role: 'user', text: '~abuse check QQ|284719305' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.abuse.check.warns', params: { sender: 'QQ|284719305', warns: 2 } },
        { key: 'core.message.abuse.check.banned' },
      ],
    },
  ]"
/>

### `abuse warn`

<CommandUsage usage="abuse warn <user> [<count>]" :params="['user=带平台前缀的用户完整 ID', 'count=增加的警告次数，默认为 1']" permission="superuser" :aliases="['ae warn']" />

为指定用户增加警告次数（`<count>` 默认为 1）。累计次数超过 `tos_warning_counts` 且用户不在白名单时，将其加入黑名单。

临时封禁时长由 `tos_temp_ban_time` 控制，实际封禁由 `tos` Hook 执行（参见 [tos](tos.md)）。

<ChatExample
  :messages="[
    { role: 'user', text: '~abuse warn QQ|284719305' },
    { role: 'bot', key: 'core.message.abuse.warn.success', params: { sender: 'QQ|284719305', count: 1, warn_count: 3 } },
  ]"
/>

### `abuse revoke`

<CommandUsage usage="abuse revoke <user> [<count>]" :params="['user=带平台前缀的用户完整 ID', 'count=减少的警告次数，默认为 1']" permission="superuser" :aliases="['ae revoke']" />

减少指定用户的警告次数（`<count>` 默认为 1）。

<ChatExample
  :messages="[
    { role: 'user', text: '~abuse revoke QQ|284719305' },
    { role: 'bot', key: 'core.message.abuse.revoke.success', params: { sender: 'QQ|284719305', count: 1, warn_count: 2 } },
  ]"
/>

### `abuse clear`

<CommandUsage usage="abuse clear <user>" :params="['user=带平台前缀的用户完整 ID']" permission="superuser" :aliases="['ae clear']" />

清零指定用户的警告次数。

<ChatExample
  :messages="[
    { role: 'user', text: '~abuse clear QQ|284719305' },
    { role: 'bot', key: 'core.message.abuse.clear.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

### `abuse untempban`

<CommandUsage usage="abuse untempban <user>" :params="['user=带平台前缀的用户完整 ID']" permission="superuser" :aliases="['ae untempban']" />

解除用户的临时封禁，具体操作交由 `tos.remove_temp_ban` Hook 执行。

<ChatExample
  :messages="[
    { role: 'user', text: '~abuse untempban QQ|284719305' },
    { role: 'bot', key: 'core.message.abuse.untempban.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

## 黑白名单

### `abuse ban`

<CommandUsage usage="abuse ban <user>" :params="['user=带平台前缀的用户完整 ID']" permission="superuser" :aliases="['ae ban']" />

将用户加入黑名单，并同时移出白名单。

<ChatExample
  :messages="[
    { role: 'user', text: '~abuse ban QQ|284719305' },
    { role: 'bot', key: 'core.message.abuse.ban.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

### `abuse unban`

<CommandUsage usage="abuse unban <user>" :params="['user=带平台前缀的用户完整 ID']" permission="superuser" :aliases="['ae unban']" />

将用户移出黑名单。

<ChatExample
  :messages="[
    { role: 'user', text: '~abuse unban QQ|284719305' },
    { role: 'bot', key: 'core.message.abuse.unban.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

### `abuse trust`

<CommandUsage usage="abuse trust <user>" :params="['user=带平台前缀的用户完整 ID']" permission="superuser" :aliases="['ae trust']" />

将用户加入白名单，并同时移出黑名单。白名单用户不会因警告被封禁。

<ChatExample
  :messages="[
    { role: 'user', text: '~abuse trust QQ|284719305' },
    { role: 'bot', key: 'core.message.abuse.trust.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

### `abuse distrust`

<CommandUsage usage="abuse distrust <user>" :params="['user=带平台前缀的用户完整 ID']" permission="superuser" :aliases="['ae distrust']" />

将用户移出白名单。

<ChatExample
  :messages="[
    { role: 'user', text: '~abuse distrust QQ|284719305' },
    { role: 'bot', key: 'core.message.abuse.distrust.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

## 场景屏蔽

### `abuse block`

<CommandUsage usage="abuse block <target>" :params="['target=带 QQ|Group| 前缀的场景 ID']" permission="superuser" platforms="QQ" :aliases="['ae block']" />

仅在 QQ 平台可用，屏蔽指定场景。`<target>` 必须是以 `QQ|Group|` 开头的完整 ID，不可为当前场景。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~abuse block QQ|Group|736194825' },
    { role: 'bot', key: 'core.message.abuse.block.success', params: { target: 'QQ|Group|736194825' } },
  ]"
/>

### `abuse unblock`

<CommandUsage usage="abuse unblock <target>" :params="['target=带 QQ|Group| 前缀的场景 ID']" permission="superuser" platforms="QQ" :aliases="['ae unblock']" />

仅在 QQ 平台可用，解除指定场景的屏蔽。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~abuse unblock QQ|Group|736194825' },
    { role: 'bot', key: 'core.message.abuse.unblock.success', params: { target: 'QQ|Group|736194825' } },
  ]"
/>
