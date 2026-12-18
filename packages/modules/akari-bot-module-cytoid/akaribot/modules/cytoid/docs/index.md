---
hero:
  image: /module-cytoid/assets/cytoid.jpg
  alt: Cytoid 游戏画面
  tagline: 查询玩家资料，生成 B30 与 R10 成绩图。
  fit: cover
---

# cytoid

此模块用于查询 Cytoid 玩家资料，生成 B30（最佳 30 首）与 R10（最近 10 首）成绩图片，并支持绑定发送者的 Cytoid 账号。

## 命令

### `cytoid profile`

<CommandUsage usage="cytoid profile [<username>]" :params="['username=Cytoid 用户名']" permission="public" :aliases="['ctd profile']" />

此命令用于查询用户资料，返回头像图片，以及经验、等级、Rating 与评级分布。省略用户名时，机器人将查询发送者绑定的账号。

若未绑定账号，此命令会提示先执行 `~cytoid bind`。目标用户不存在时返回未找到用户的提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~cytoid profile wdljt' },
    {
      role: 'bot',
      lines: [
        { key: 'cytoid.message.profile.uid', params: { uid: 'wdljt' } },
        { key: 'cytoid.message.profile.nickname', params: { nickname: 'wdljt' } },
        { key: 'cytoid.message.profile.basic_exp', params: { exp: 18420 } },
        { key: 'cytoid.message.profile.level_exp', params: { exp: 42650 } },
        { key: 'cytoid.message.profile.total_exp', params: { exp: 61070 } },
        { key: 'cytoid.message.profile.current_level', params: { level: 82 } },
        { key: 'cytoid.message.profile.next_level_exp', params: { exp: 62500 } },
        { key: 'cytoid.message.profile.rating', params: { rating: '15.42' } },
        { key: 'cytoid.message.profile.grade', params: { grade: 'MAX: 18, SSS: 94, SS: 41, S: 12' } },
      ],
    },
    { role: 'user', text: '~cytoid profile' },
    { role: 'bot', key: 'cytoid.message.user_unbound', params: { cmd: '`~cytoid bind`' } },
  ]"
/>

### `cytoid b30`

<CommandUsage usage="cytoid b30 [<username>]" :params="['username=Cytoid 用户名']" permission="public" :aliases="['ctd b30']" />

此命令用于生成 B30 成绩图片。省略用户名时，机器人查询发送者绑定的账号。若未绑定账号，此命令会提示先执行 `~cytoid bind`。

<ChatExample
  :log="[
    '用户：~cytoid b30 wdljt',
    '机器人：![B30 成绩图片](b30-wdljt.webp)',
  ]"
/>

### `cytoid r10`

<CommandUsage usage="cytoid r10 [<username>]" :params="['username=Cytoid 用户名']" permission="public" :aliases="['ctd r10']" />

此命令用于生成 R10 成绩图片，参数与 `~cytoid b30` 相同。若未绑定账号，此命令同样会提示先执行 `~cytoid bind`。

<ChatExample
  :log="[
    '用户：~cytoid r10 skisk',
    '机器人：![R10 成绩图片](r10-skisk.webp)',
  ]"
/>

### `cytoid bind`

<CommandUsage usage="cytoid bind <username>" :params="['username=要绑定的 Cytoid 用户名']" permission="public" :aliases="['ctd bind']" />

此命令用于绑定 Cytoid 用户名。绑定按照发送者保存，同一用户在任何会话中均可以使用该绑定。用户名不存在时返回绑定失败提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~cytoid bind cytoid' },
    { role: 'bot', key: 'cytoid.message.bind.success', params: { user: 'Cytoid Admin(cytoid)' } },
  ]"
/>

### `cytoid unbind`

<CommandUsage usage="cytoid unbind" permission="public" :aliases="['ctd unbind']" />

此命令用于解除发送者的账号绑定。解绑后，未提供用户名执行查询前需要重新执行 `~cytoid bind`。

<ChatExample
  :messages="[
    { role: 'user', text: '~cytoid unbind' },
    { role: 'bot', key: 'cytoid.message.unbind.success' },
  ]"
/>
