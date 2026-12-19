---
hero:
  image: /module-arcaea/assets/arcaea.jpg
  alt: Arcaea 游戏画面
  tagline: 查询最新版本、游玩排行，随机抽曲并计算单曲潜力值。
  fit: cover
---

# arcaea

此模块可以查询 Arcaea 的最新版本与下载地址、官方游玩排行榜，随机抽取一首曲目，并按分数与谱面定数计算单曲潜力值。

## 命令

### `arcaea download`

<CommandUsage usage="arcaea download" permission="public" :aliases="['arc download']" />

此命令用于查询游戏 Android 安装包（APK）的最新版本号与下载地址。查询失败时返回错误提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~arcaea download' },
    { role: 'bot', key: 'arcaea.message.download', params: { version: '7.1.0c', url: '`https://arcaea-static.lowiro-cdn.net/release/arcaea_7.1.0c.apk`' } },
  ]"
/>

### `arcaea random`

<CommandUsage usage="arcaea random" permission="public" :aliases="['arc random']" />

此命令用于从官方曲目列表中随机抽取一首曲目，并附上曲绘。曲绘缺失时仅发送曲目名称。查询失败时返回错误提示。

<ChatExample
  :log="[
    '用户：~arcaea random',
    '机器人：PUPA',
  ]"
/>

### `arcaea rank free`

<CommandUsage usage="arcaea rank free" permission="public" :aliases="['arc rank free']" />

此命令用于查看当前免费曲目的游玩排行榜，输出名次、曲目名称与状态。查询失败时返回错误提示。

<ChatExample
  :log="[
    '用户：~arcaea rank free',
    '机器人：1. Kanagawa Cyber Culvert (0)',
    '2. Remind the Souls (Short Version) (0)',
    '3. Lost Civilization (0)',
  ]"
/>

### `arcaea rank paid`

<CommandUsage usage="arcaea rank paid" permission="public" :aliases="['arc rank paid']" />

此命令用于查看当前付费曲目的游玩排行榜，输出名次、曲目名称与状态。查询失败时返回错误提示。

<ChatExample
  :log="[
    '用户：~arcaea rank paid',
    '机器人：1. Tr!cK Ma?tEr (0)',
    '2. DEINOS PHAINEIN (0)',
    '3. Grievous Lady (3)',
  ]"
/>

### `arcaea calc`

<CommandUsage usage="arcaea calc <score> <rating>" :params="['score=游玩分数', 'rating=谱面定数']" permission="public" :aliases="['arc calc']" />

此命令用于按分数与谱面定数计算单曲潜力值。

计算规则如下：

- 分数不低于 10000000 时，按 `谱面定数 + 2` 计算。
- 分数为 9800000 至 9999999 时，按 `谱面定数 + 1 + (分数 - 9800000) / 200000` 计算。
- 分数低于 9800000 时，按 `谱面定数 + (分数 - 9500000) / 300000` 计算。

结果保留 2 位小数，若低于 0 则按 0 输出。

<ChatExample
  :log="[
    '用户：~arcaea calc 9980000 10.5',
    '机器人：11.59',
  ]"
/>
