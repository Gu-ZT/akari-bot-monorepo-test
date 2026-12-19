---
hero:
  image: /module-phigros/assets/phigros.jpg
  alt: Phigros 游戏画面
  tagline: 绑定云存档后查询 B30、单曲成绩、解锁进度与曲目资料。
  fit: cover
---

# phigros

查看 Phigros 曲目资料与随机抽歌无需绑定账号。绑定云存档后，还可以查询 B30、单曲成绩、账号概览、解锁进度与游戏设置。

绑定入口有 2 种：国服玩家在私聊执行 <CommandInline command="phigros login" /> 扫码登录，国服与国际服玩家也都可以用 <CommandInline command="phigros bind <SessionToken>" /> 直接绑定令牌。

<CommandInline command="phigros refresh" />、<CommandInline command="phigros b30" />、<CommandInline command="phigros info" />、<CommandInline command="phigros unlock" />、<CommandInline command="phigros settings" /> 与 <CommandInline command="phigros score" /> 均依赖已绑定的云存档。

## 命令

### `phigros bind`

<CommandUsage usage="phigros bind <sessiontoken> [-i]" :params="['sessiontoken=云存档 SessionToken']" permission="public" :options="[{flag: '-i', desc: '表示国际服账号。'}]" :aliases="['pgr bind', 'phi bind']" />

传入云存档 `SessionToken` 绑定账号，附加 `-i` 时按国际服处理。令牌格式无效会中止绑定。在群聊等公开会话中执行时，机器人会先发出泄露警告并撤回命令消息。

### `phigros login`

<CommandUsage usage="phigros login" permission="public" :aliases="['pgr login', 'phi login']" />

仅限私聊，通过 TapTap 扫码登录并绑定国服账号。机器人发送授权二维码或链接后，确认授权即自动拉取 `SessionToken` 完成绑定。二维码过期、取消授权或登录失败时返回对应提示。

### `phigros unbind`

<CommandUsage usage="phigros unbind" permission="public" :aliases="['pgr unbind', 'phi unbind']" />

解除当前用户的云存档绑定。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~phigros unbind' },
    { role: 'bot', key: 'phigros.message.unbind.success' },
  ]"
/>

### `phigros refresh`

<CommandUsage usage="phigros refresh" permission="public" :aliases="['pgr refresh', 'phi refresh']" />

刷新当前账号的 `SessionToken`，旧令牌随即失效。新令牌在后台自动保存，回复中隐去明文。

### `phigros b30`

<CommandUsage usage="phigros b30" permission="public" :aliases="['pgr b30', 'phi b30']" />

生成当前账号的 B30 排名图片。

### `phigros info`

<CommandUsage usage="phigros info" permission="public" :aliases="['pgr info', 'phi info']" />

汇总账号概览，包含昵称、RKS、课题分、版本、各难度统计与 Data 值。

### `phigros unlock`

<CommandUsage usage="phigros unlock" permission="public" :aliases="['pgr unlock', 'phi unlock']" />

列出已解锁曲目、收藏品、背景、头像数量与第 8 章进度。

### `phigros settings`

<CommandUsage usage="phigros settings" permission="public" :aliases="['pgr settings', 'phi settings']" />

读取游戏内设置项，包括设备名称、背景亮度、音量、谱面延迟、按键缩放与各项辅助开关状态。

### `phigros score`

<CommandUsage usage="phigros score <song_name>" :params="['song_name=曲名，匹配时忽略标点与大小写']" permission="public" :aliases="['pgr score', 'phi score']" />

查询指定曲目各难度的成绩，本机存在对应封面时会一并发送。无匹配曲目时提示未找到曲目。

### `phigros song`

<CommandUsage usage="phigros song <song_name>" :params="['song_name=曲名，匹配时忽略标点与大小写']" permission="public" :aliases="['pgr song', 'phi song']" />

查询曲目资料与谱面定数、谱师信息，存在对应封面时会一并发送。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~phigros song Dlyrotz' },
    {
      role: 'bot',
      lines: [
        { key: 'phigros.message.song.title', params: { name: 'Dlyrotz', artist: 'Likey' } },
        { key: 'phigros.message.song.illustrator', params: { illustrator: 'DoublePian' } },
        { key: 'phigros.message.song.chart', params: { difficulty: 'EZ', constant: '4.0', charter: 'Su1fuR' } },
        { key: 'phigros.message.song.chart', params: { difficulty: 'HD', constant: '9.1', charter: 'Su1fuR' } },
        { key: 'phigros.message.song.chart', params: { difficulty: 'IN', constant: '13.7', charter: 'XMT小咩兔 vs. Barbarianerman' } },
      ],
    },
  ]"
/>

### `phigros random`

<CommandUsage usage="phigros random" permission="public" :aliases="['pgr random', 'phi random']" />

随机抽取并展示一首曲目，存在对应封面时会一并发送。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~phigros random' },
    {
      role: 'bot',
      lines: [
        { key: 'phigros.message.song.title', params: { name: 'Cthugha', artist: 'USAO' } },
        { key: 'phigros.message.song.illustrator', params: { illustrator: '谷地（青鸟 modified）' } },
        { key: 'phigros.message.song.chart', params: { difficulty: 'EZ', constant: '6.0', charter: 'Barbarianerman' } },
        { key: 'phigros.message.song.chart', params: { difficulty: 'HD', constant: '10.4', charter: 'Barbarianerman' } },
        { key: 'phigros.message.song.chart', params: { difficulty: 'IN', constant: '16.0', charter: 'Gausbon' } },
        { key: 'phigros.message.song.chart', params: { difficulty: 'AT', constant: '16.1', charter: '百九十八 feat. NerSAN' } },
      ],
    },
  ]"
/>

### `phigros update`

<CommandUsage usage="phigros update [--no-illus]" permission="superuser" :options="[{flag: '--no-illus', desc: '跳过曲绘下载。'}]" :aliases="['pgr update', 'phi update']" />

手动更新曲目信息与封面图片，传入 `--no-illus` 时仅更新曲目信息。模块同时配有定时自动更新。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~phigros update' },
    { role: 'bot', key: 'message.success' },
  ]"
/>

常见异常提示：

- 本机曲目资料未初始化或格式过旧时，提示先执行 <CommandInline command="phigros update" />。
- 登录令牌失效时，提示重新绑定账号。
- 云存档拉取失败且无可用本机缓存时，返回获取失败的提示。
