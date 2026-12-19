---
hero:
  image: /module-arcaea/assets/arcaea.jpg
  alt: Arcaea 游戏画面
  tagline: 查询最新版本、游玩排行，随机抽曲并计算单曲潜力值。
  fit: cover
---

# arcaea

提供 Arcaea 最新版本与下载地址查询、官方游玩排行、随机抽曲及单曲潜力值计算。

## 命令

联网查询类命令在请求失败时返回错误提示。

### `arcaea download`

<CommandUsage usage="arcaea download" permission="public" :aliases="['arc download']" />

查询游戏 Android 安装包（APK）的最新版本号与下载地址。

<ChatExample
  :messages="[
    { role: 'user', text: '~arcaea download' },
    { role: 'bot', key: 'arcaea.message.download', params: { version: '7.1.0c', url: '`https://arcaea-static.lowiro-cdn.net/release/arcaea_7.1.0c.apk`' } },
  ]"
/>

### `arcaea random`

<CommandUsage usage="arcaea random" permission="public" :aliases="['arc random']" />

从官方曲目列表中随机抽取 1 首曲目并附上曲绘。曲绘缺失时仅发送曲目名称。

<ChatExample
  :log="[
    '用户：~arcaea random',
    '机器人：PUPA',
  ]"
/>

### `arcaea rank free`

<CommandUsage usage="arcaea rank free" permission="public" :aliases="['arc rank free']" />

查看当前免费曲目的游玩排行榜，输出名次、曲目名称与状态。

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

查看当前付费曲目的游玩排行榜，输出名次、曲目名称与状态。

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

按分数与谱面定数离线计算单曲潜力值。

分段公式：

- 分数不低于 10000000：`谱面定数 + 2`。
- 分数为 9800000 至 9999999：`谱面定数 + 1 + (分数 - 9800000) / 200000`。
- 分数低于 9800000：`谱面定数 + (分数 - 9500000) / 300000`。

结果保留 2 位小数，低于 0 时按 0 输出。

<ChatExample
  :log="[
    '用户：~arcaea calc 9980000 10.5',
    '机器人：11.59',
  ]"
/>
