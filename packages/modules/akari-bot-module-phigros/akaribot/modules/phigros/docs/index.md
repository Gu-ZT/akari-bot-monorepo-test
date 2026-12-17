---
hero:
  image: /module-phigros/assets/phigros.jpg
  alt: Phigros 游戏画面
  tagline: 绑定云存档后查询 B30、单曲成绩、解锁进度与曲目资料。
  fit: cover
---

# phigros

此模块可以查询 Phigros 曲目资料与随机曲目，并在绑定云存档后查询 B30、单曲成绩、解锁进度与游戏设置。

首次使用建议按以下步骤操作：

1. 在私聊中执行 `~phigros login`（国服扫码）或 `~phigros bind <SessionToken>` 绑定云存档。
2. 绑定完成后，使用 `~phigros b30`、`~phigros score` 等命令查询成绩。

查询曲目资料（`~phigros song`）与随机抽取曲目（`~phigros random`）无需绑定账号。

## 命令

### `phigros bind`

<CommandUsage usage="phigros bind <sessiontoken> [-i]" :params="['sessiontoken=云存档 SessionToken']" permission="public" :options="[{flag: '-i', desc: '表示国际服账号。'}]" :aliases="['pgr bind', 'phi bind']" />

此命令使用云存档 SessionToken 绑定账号。SessionToken 格式无效时，命令会直接拒绝执行。在群聊等公开会话中执行时，机器人会先发送令牌泄露警告并撤回命令消息。

### `phigros login`

<CommandUsage usage="phigros login" permission="public" :aliases="['pgr login', 'phi login']" />

此命令仅限私聊使用，通过 TapTap 扫码登录并绑定国服账号。执行时依次展示授权二维码或链接、轮询授权结果、获取 SessionToken 并完成绑定。二维码过期、授权取消与登录失败分别返回对应提示。

### `phigros unbind`

<CommandUsage usage="phigros unbind" permission="public" :aliases="['pgr unbind', 'phi unbind']" />

此命令用于解除当前用户的绑定。

<ChatExample
  :messages="[
    { role: 'user', text: '~phigros unbind' },
    { role: 'bot', key: 'phigros.message.unbind.success' },
  ]"
/>

### `phigros refresh`

<CommandUsage usage="phigros refresh" permission="public" :aliases="['pgr refresh', 'phi refresh']" />

刷新当前账号的 SessionToken，原有令牌会立即失效。刷新后机器人会在后台自动保存新令牌并隐藏令牌明文。使用前需要先绑定账号。

### `phigros b30`

<CommandUsage usage="phigros b30" permission="public" :aliases="['pgr b30', 'phi b30']" />

查询 B30 列表，以图片形式返回排名结果。使用前需要先绑定账号。

### `phigros info`

<CommandUsage usage="phigros info" permission="public" :aliases="['pgr info', 'phi info']" />

查询账号概览。使用前需要先绑定账号。

### `phigros unlock`

<CommandUsage usage="phigros unlock" permission="public" :aliases="['pgr unlock', 'phi unlock']" />

查询解锁进度。使用前需要先绑定账号。

### `phigros settings`

<CommandUsage usage="phigros settings" permission="public" :aliases="['pgr settings', 'phi settings']" />

查询游戏设置。使用前需要先绑定账号。

### `phigros score`

<CommandUsage usage="phigros score <song_name>" :params="['song_name=曲名，匹配时忽略标点与大小写']" permission="public" :aliases="['pgr score', 'phi score']" />

查询指定歌曲各难度的成绩，曲绘存在时附带曲绘图片。使用前需要先绑定账号。

### `phigros song`

<CommandUsage usage="phigros song <song_name>" :params="['song_name=曲名，匹配时忽略标点与大小写']" permission="public" :aliases="['pgr song', 'phi song']" />

查询歌曲资料与谱面信息，曲绘存在时附带曲绘图片。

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

随机展示一首歌曲，曲绘存在时附带曲绘图片。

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

更新曲目信息与曲绘图片。除定时自动更新外，超级用户也可以通过此命令手动更新。

<ChatExample
  :messages="[
    { role: 'user', text: '~phigros update' },
    { role: 'bot', key: 'message.success' },
  ]"
/>

本机曲目资料尚未初始化或版本过旧时，查询命令会提示先执行 `~phigros update`。登录令牌失效时，机器人会提示重新绑定账号。云存档读取失败时，机器人会返回获取失败的提示。
