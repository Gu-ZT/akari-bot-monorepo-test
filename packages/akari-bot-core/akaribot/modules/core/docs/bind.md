---
order: 40
---

# bind

将不同平台上的同一用户、同一现实场景归入同一 Union（用户组或场景组）。

日常使用通常对应 3 种场景：

- **跨平台合并个人数据**：在私聊中执行 <CommandInline command="bind start" /> 生成绑定码，再前往另一个平台的私聊执行 <CommandInline command="bind token <绑定码>" />。
- **多机器人同群去重**：先合并场景组，再通过 <CommandInline command="bind channel set <编号>" /> 将同一现实群聊归入相同消息通道，使命令与推送仅执行 1 次。
- **查看当前 ID 与身份**：执行 <CommandInline command="bind whoami" /> 查看完整用户 ID、场景 ID 与权限角色。

| 命令 | 权限 | 用途 |
| --- | --- | --- |
| `bind` | 公开 | 查看当前用户与场景所属的 Union 及绑定账号 |
| `bind whoami` | 公开 | 查看发送者与当前场景的平台 ID、Union ID 与权限角色 |
| `bind self` | 公开 | 列出当前用户绑定的全部账号 |
| `bind start` | 公开（群聊需要管理员） | 生成绑定码 |
| `bind token` | 公开（群聊需要管理员） | 使用绑定码完成绑定 |
| `bind self remove` | 公开 | 解绑当前用户的指定账号 |
| `bind target` | 场景管理员 | 查看当前场景绑定的平台入口 |
| `bind target remove` | 场景管理员 | 解绑当前场景的指定平台入口 |
| `bind channel` | 场景管理员 | 查看当前场景的消息通道编号与共享场景 |
| `bind channel set` | 场景管理员 | 设置当前场景的消息通道编号 |
| `bind channel reset` | 场景管理员 | 重置消息通道编号为默认值 |
| `bind channel priority set` | 场景管理员 | 设置主动推送优先级（0 至 100） |
| `bind channel priority reset` | 场景管理员 | 重置主动推送优先级为 0 |
| `bind auto` | 场景管理员 | 自动配对同一场景内的其他机器人实例 |
| `bind channel probe` / `confirm` | 公开（内部） | 响应 `bind auto` 握手请求 |

## 查看身份与绑定

### `bind`

<CommandUsage usage="bind" permission="public" />

查看当前用户与当前场景各自所属的 Union，以及其中已绑定的平台账号。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~bind' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.bind.self.info', params: { id: 'USID|7C4F0B2E9A1D4E6B8C3A5F7D1E9B2C4A' } },
        { key: 'core.message.bind.self.info.bound', params: { count: 1 } },
        'QQ|284719305',
        { key: 'core.message.bind.target.info', params: { id: 'UTID|3E8C1A5F7B9D2E4C6A8B0D2F4E6C8A1B' } },
        { key: 'core.message.bind.target.info.bound', params: { count: 1 } },
        { key: 'core.message.bind.target.info.entry', params: { id: 'QQ|Group|736194825', channel: 1 } },
      ],
    },
  ]"
/>

### `bind whoami`

<CommandUsage usage="bind whoami" permission="public" :aliases="['whoami']" />

显示发送者与当前场景的平台 ID 与 Union ID，并标注场景管理员、平台原生管理员与超级用户身份。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~bind whoami' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.bind.whoami.sender', params: { id: 'QQ|284719305' } },
        { key: 'core.message.bind.whoami.target', params: { id: 'QQ|Group|736194825' } },
        { key: 'core.message.bind.whoami.sender.union', params: { id: 'USID|7C4F0B2E9A1D4E6B8C3A5F7D1E9B2C4A' } },
        { key: 'core.message.bind.whoami.target.union', params: { id: 'UTID|3E8C1A5F7B9D2E4C6A8B0D2F4E6C8A1B' } },
      ],
    },
  ]"
/>

### `bind self`

<CommandUsage usage="bind self" permission="public" />

列出当前用户绑定的全部账号。

<ChatExample
  :messages="[
    { role: 'user', text: '~bind self' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.bind.self.info', params: { id: 'USID|7C4F0B2E9A1D4E6B8C3A5F7D1E9B2C4A' } },
        { key: 'core.message.bind.self.info.bound', params: { count: 1 } },
        'QQ|284719305',
      ],
    },
  ]"
/>

## 绑定与解绑

### `bind start`

<CommandUsage usage="bind start" permission="public" />

生成绑定码（群聊中需要场景管理员权限）。

私聊生成的绑定码同时绑定发送者与私聊场景，群聊生成的绑定码仅合并场景组。

<ChatExample
  :messages="[
    { role: 'user', text: '~bind start' },
    { role: 'bot', key: 'core.message.bind.code.private.sent' },
  ]"
/>

### `bind token`

<CommandUsage usage="bind token <code>" :params="['code=另一处生成的绑定码']" permission="public" />

使用绑定码完成绑定（群聊中需要场景管理员权限）。绑定码仅限同类场景使用，跨类型、无效或过期时都会被拒绝并提示。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~bind token 7K3M9Q' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.bind.target.success', params: { id: 'UTID|3E8C1A5F7B9D2E4C6A8B0D2F4E6C8A1B' } },
        { key: 'core.message.bind.target.info.bound', params: { count: 2 } },
        { key: 'core.message.bind.target.info.entry', params: { id: 'QQ|Group|736194825', channel: 1 } },
        { key: 'core.message.bind.target.info.entry', params: { id: 'QQ|Group|891405623', channel: 2 } },
      ],
    },
  ]"
/>

### `bind self remove`

<CommandUsage usage="bind self remove <user>" :params="['user=带平台前缀的用户完整 ID']" permission="public" />

解绑当前用户的指定账号，执行前需要确认。最后一个账号不可解绑。

<ChatExample
  :messages="[
    { role: 'user', text: '~bind self remove QQ|519402863' },
    { role: 'bot', key: 'core.message.bind.self.remove.confirm', params: { id: 'QQ|519402863' } },
    { role: 'user', text: '是' },
    { role: 'bot', key: 'core.message.bind.self.remove.success', params: { id: 'QQ|519402863' } },
  ]"
/>

### `bind target`

<CommandUsage usage="bind target" permission="admin" />

查看当前场景绑定的平台入口。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~bind target' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.bind.target.info', params: { id: 'UTID|3E8C1A5F7B9D2E4C6A8B0D2F4E6C8A1B' } },
        { key: 'core.message.bind.target.info.bound', params: { count: 2 } },
        { key: 'core.message.bind.target.info.entry', params: { id: 'QQ|Group|736194825', channel: 1 } },
        { key: 'core.message.bind.target.info.entry', params: { id: 'QQ|Group|891405623', channel: 2 } },
      ],
    },
  ]"
/>

### `bind target remove`

<CommandUsage usage="bind target remove <target>" :params="['target=带平台前缀的场景完整 ID']" permission="admin" />

解绑当前场景的指定平台入口，执行前需要确认。最后一个入口不可解绑。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~bind target remove QQ|Group|891405623' },
    { role: 'bot', key: 'core.message.bind.target.remove.confirm', params: { id: 'QQ|Group|891405623' } },
    { role: 'user', text: '是' },
    { role: 'bot', key: 'core.message.bind.target.remove.success', params: { id: 'QQ|Group|891405623' } },
  ]"
/>

## 消息通道与优先级

### `bind channel`

<CommandUsage usage="bind channel" permission="admin" />

查看当前场景的消息通道编号，以及共用该通道的其他场景数量与编号。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~bind channel' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.bind.channel.info', params: { channel: 1 } },
        { key: 'core.message.bind.channel.info.shared', params: { count: 1 } },
        { key: 'core.message.bind.channel.info.entry', params: { id: 'QQ|Group|736194825', priority: 0 } },
      ],
    },
  ]"
/>

### `bind channel set`

<CommandUsage usage="bind channel set <channel>" :params="['channel=消息通道号']" permission="admin" />

设置当前场景的消息通道编号。相同通道编号的场景会在命令执行与消息推送时去重。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~bind channel set 2' },
    { role: 'bot', key: 'core.message.bind.channel.set.success', params: { channel: 2 } },
  ]"
/>

### `bind channel reset`

<CommandUsage usage="bind channel reset" permission="admin" />

将当前场景的消息通道编号重置为默认值。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~bind channel reset' },
    { role: 'bot', key: 'core.message.bind.channel.reset.success', params: { channel: 3 } },
  ]"
/>

### `bind channel priority set`

<CommandUsage usage="bind channel priority set <priority>" :params="['priority=主动推送优先级，取值范围 0 到 100 的整数']" permission="admin" />

设置当前场景的主动推送优先级，取值范围为 0 到 100 的整数，数值越大越优先。超出范围时返回错误提示。

同一条消息通道内的多个场景按优先级从高到低排列。主动推送消息由排在首位的场景发送，该场景的客户端离线时由下一个场景发送。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~bind channel priority set 30' },
    { role: 'bot', key: 'core.message.bind.channel.priority.set.success', params: { priority: 30 } },
  ]"
/>

### `bind channel priority reset`

<CommandUsage usage="bind channel priority reset" permission="admin" />

将当前场景的主动推送优先级重置为 0。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~bind channel priority reset' },
    { role: 'bot', key: 'core.message.bind.channel.priority.reset.success' },
  ]"
/>

## 自动配对与内部握手

### `bind auto`

<CommandUsage usage="bind auto" permission="admin" :aliases="['connect']" />

仅在 `enable_bind_auto` 启用时注册，用于与同一场景内的其他机器人实例自动配对。

配对完成后，2 个实例合并场景组、统一消息通道编号，并相互记录对方账号以屏蔽互发消息。

### `bind channel probe`

<CommandUsage usage="bind channel probe <token>" :params="['token=一次性握手口令']" permission="public" />

内部命令，由 <CommandInline command="bind auto" /> 自动触发以响应握手请求。口令仅可使用 1 次，用后失效。

### `bind channel confirm`

<CommandUsage usage="bind channel confirm <token>" :params="['token=一次性握手口令']" permission="public" />

内部命令，由 <CommandInline command="bind auto" /> 自动触发以结束握手。双方确认处于同一场景后，将 2 个场景合并至同一条消息通道。

## 绑定码与数据规则

- 绑定码为 6 位大写字母与数字，有效期 300 秒，仅保存在 Server 进程内存中，重启后立即失效。
- 场景数据中的 `command_prefix` 与 `command_alias` 随场景 Union 一起迁移，绑定后以合并结果为准。
