---
hero:
  image: /module-cytoid/assets/cytoid.jpg
  alt: Cytoid 游戏画面
  tagline: 查询玩家资料，生成 B30 与 R10 成绩图。
  fit: cover
---

# cytoid

查询 Cytoid 玩家资料、生成 B30（最佳 30 首）与 R10（最近 10 首）成绩图片，并支持绑定玩家账号。

## 命令

`profile`、`b30` 与 `r10` 均可省略用户名以查询已绑定的账号。未绑定时提示先执行 <CommandInline command="cytoid bind" />，目标用户不存在时返回未找到提示。

### `cytoid profile`

<CommandUsage usage="cytoid profile [<username>]" :params="['username=Cytoid 用户名']" permission="public" :aliases="['ctd profile']" />

获取玩家头像以及经验、等级、Rating 与评级分布。

示例：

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

生成 B30 成绩图片，最多展示 30 条最佳记录。

示例：

<ChatExample
  :log="[
    '用户：~cytoid b30 wdljt',
    '机器人：![B30 成绩图片](b30-wdljt.webp)',
  ]"
/>

### `cytoid r10`

<CommandUsage usage="cytoid r10 [<username>]" :params="['username=Cytoid 用户名']" permission="public" :aliases="['ctd r10']" />

生成 R10 成绩图片，展示最近 60 天内最多 10 条成绩，参数写法同 <CommandInline command="cytoid b30" />。

示例：

<ChatExample
  :log="[
    '用户：~cytoid r10 skisk',
    '机器人：![R10 成绩图片](r10-skisk.webp)',
  ]"
/>

### `cytoid bind`

<CommandUsage usage="cytoid bind <username>" :params="['username=要绑定的 Cytoid 用户名']" permission="public" :aliases="['ctd bind']" />

将 Cytoid 用户名绑定到当前发送者，在所有会话中通用。用户名不存在时返回绑定失败提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~cytoid bind cytoid' },
    { role: 'bot', key: 'cytoid.message.bind.success', params: { user: 'Cytoid Admin(cytoid)' } },
  ]"
/>

### `cytoid unbind`

<CommandUsage usage="cytoid unbind" permission="public" :aliases="['ctd unbind']" />

解除当前发送者的账号绑定。之后若想省略用户名查询，需重新执行 <CommandInline command="cytoid bind" />。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~cytoid unbind' },
    { role: 'bot', key: 'cytoid.message.unbind.success' },
  ]"
/>
