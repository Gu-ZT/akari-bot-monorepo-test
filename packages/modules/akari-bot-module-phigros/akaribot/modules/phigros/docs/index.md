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

1. 在私聊中执行 <CommandInline command="phigros login" />（国服扫码登录）或 <CommandInline command="phigros bind <SessionToken>" /> 绑定云存档。
2. 绑定完成后，使用 <CommandInline command="phigros b30" />、<CommandInline command="phigros score" /> 等命令查询成绩。

查询曲目资料（<CommandInline command="phigros song" />）与随机抽取曲目（<CommandInline command="phigros random" />）无需绑定账号。

## 命令

### `phigros bind`

<CommandUsage usage="phigros bind <sessiontoken> [-i]" :params="['sessiontoken=云存档 SessionToken']" permission="public" :options="[{flag: '-i', desc: '表示国际服账号。'}]" :aliases="['pgr bind', 'phi bind']" />

此命令用于绑定 Phigros 云存档账号。执行时传入云存档 SessionToken，传入 `-i` 选项时绑定国际服账号。若 SessionToken 格式无效，机器人会提示格式错误并中止绑定。

在群聊等公开会话中执行时，机器人会先发送令牌泄露警告并撤回命令消息。

### `phigros login`

<CommandUsage usage="phigros login" permission="public" :aliases="['pgr login', 'phi login']" />

此命令仅限私聊使用，通过 TapTap 扫码登录并绑定国服账号。

执行后，机器人会发送授权二维码或链接，并在你确认授权后自动获取 SessionToken 完成绑定。若二维码过期、授权被取消或登录失败，机器人会返回对应提示。

### `phigros unbind`

<CommandUsage usage="phigros unbind" permission="public" :aliases="['pgr unbind', 'phi unbind']" />

此命令用于解除当前用户的云存档绑定。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~phigros unbind' },
    { role: 'bot', key: 'phigros.message.unbind.success' },
  ]"
/>

### `phigros refresh`

<CommandUsage usage="phigros refresh" permission="public" :aliases="['pgr refresh', 'phi refresh']" />

此命令用于刷新当前账号的 SessionToken，原有令牌会立即失效。刷新后，机器人会在后台自动保存新令牌并隐藏令牌明文。使用前需要先绑定账号。

### `phigros b30`

<CommandUsage usage="phigros b30" permission="public" :aliases="['pgr b30', 'phi b30']" />

此命令用于查询当前账号的 B30 列表，并以图片形式返回排名结果。使用前需要先绑定账号。

### `phigros info`

<CommandUsage usage="phigros info" permission="public" :aliases="['pgr info', 'phi info']" />

此命令用于查询当前账号的概览信息，包括昵称、RKS、课题分、版本、各难度统计与 Data 值。使用前需要先绑定账号。

### `phigros unlock`

<CommandUsage usage="phigros unlock" permission="public" :aliases="['pgr unlock', 'phi unlock']" />

此命令用于查询当前账号的解锁进度，包括已解锁曲目、收藏品、背景、头像数量以及第八章进度。使用前需要先绑定账号。

### `phigros settings`

<CommandUsage usage="phigros settings" permission="public" :aliases="['pgr settings', 'phi settings']" />

此命令用于查询当前账号的游戏设置，包括设备名称、背景亮度、音量、谱面延迟、按键缩放与各项辅助开关状态。使用前需要先绑定账号。

### `phigros score`

<CommandUsage usage="phigros score <song_name>" :params="['song_name=曲名，匹配时忽略标点与大小写']" permission="public" :aliases="['pgr score', 'phi score']" />

此命令用于查询指定曲目各难度的成绩，存在对应曲目封面时会附带发送。未找到匹配曲目时，机器人会返回未找到曲目的提示。使用前需要先绑定账号。

### `phigros song`

<CommandUsage usage="phigros song <song_name>" :params="['song_name=曲名，匹配时忽略标点与大小写']" permission="public" :aliases="['pgr song', 'phi song']" />

此命令用于查询指定曲目的资料与谱面信息，存在对应曲目封面时会附带发送。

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

此命令用于随机抽取并展示一首曲目，存在对应曲目封面时会附带发送。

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

此命令用于更新曲目信息与曲目封面，传入 `--no-illus` 时仅更新曲目信息。除定时自动更新外，超级用户也可以通过此命令手动更新。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~phigros update' },
    { role: 'bot', key: 'message.success' },
  ]"
/>

常见异常提示如下：

- 本机曲目资料尚未初始化或格式过旧时，机器人会提示先执行 <CommandInline command="phigros update" />。
- 登录令牌失效时，机器人会提示重新绑定账号。
- 云存档读取失败且无可用本机缓存时，机器人会返回获取失败的提示。
