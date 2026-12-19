---
title: CHUNITHM
order: 30
description: CHUNITHM 的命令、数据源与相对舞萌 DX 的差异。
---

# CHUNITHM

此模块用于查询 CHUNITHM 的曲目资料、谱面详情与 B30 成绩。

除 <CommandInline command="chunithm update" /> 外，所有命令对所有用户开放。

<NoticeBox type="info">

CHUNITHM 的曲目资料与封面均来自落雪咖啡屋。成绩数据按照玩家选择的数据源读取，默认为落雪。若实例未配置落雪 OAuth，则使用水鱼查分器。

在舞萌 DX 中绑定的水鱼或落雪账号可直接用于 CHUNITHM。

</NoticeBox>

## 查询

### `chunithm base`

<CommandUsage usage="chunithm base <constant> [<constant_max>] [-p <page>]" :params="['constant=定数下限', 'constant_max=定数上限', 'page=页码']" permission="public" :options="[{flag: '-p <page>', desc: '指定页数，默认为 1。'}]" :aliases="['chu base']" />

按定数搜索谱面。指定 `<constant_max>` 时按照定数范围搜索，上下限顺序相反时会自动交换。定数小于或等于 0 时返回无效等级提示。

结果按照歌曲 ID 排序，逐条列出 ID、歌曲名称、难度、等级与定数。结果超过 1 页时，此命令将列表渲染为图片发送。渲染失败时以纯文本形式发送，并附带页码提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~chunithm base 14.8' },
    { role: 'bot', lines: [{ key: 'maimai.message.base', params: { constant: '14.8' } }, '118 - 腐れ外道とチョコレゐト Ultima 14+ (14.8)'] },
  ]"
/>

### `chunithm level`

<CommandUsage usage="chunithm level <level> [-p <page>]" :params="['level=等级，如 14+', 'page=页码']" permission="public" :options="[{flag: '-p <page>', desc: '指定页数，默认为 1。'}]" :aliases="['chu level']" />

按照等级搜索谱面，例如 `14` 或 `14+`。未找到匹配曲目时返回未找到曲目的提示。分页方式和输出格式与 <CommandInline command="chunithm base" /> 一致。

<ChatExample
  :messages="[
    { role: 'user', text: '~chunithm level 14+' },
    { role: 'bot', lines: [{ key: 'maimai.message.level', params: { level: '14+' } }, '7 - 初音ミクの消失 Master 14+ (14.5)'] },
  ]"
/>

### `chunithm search`

<CommandUsage usage="chunithm search <keyword> [-p <page>]" :params="['keyword=歌名或其一部分', 'page=页码']" permission="public" :options="[{flag: '-p <page>', desc: '指定页数，默认为 1。'}]" :aliases="['chu search']" />

按照歌曲名称搜索曲目，关键词可以为歌曲名称的一部分。搜索仅匹配歌曲名称。

未找到匹配曲目时返回未找到曲目的提示。分页方式和输出格式与 <CommandInline command="chunithm base" /> 一致。

<ChatExample
  :messages="[
    { role: 'user', text: '~chunithm search Grievous' },
    { role: 'bot', lines: [{ key: 'maimai.message.search', params: { keyword: 'Grievous' } }, '751 - Grievous Lady'] },
  ]"
/>

### `chunithm chart`

<CommandUsage usage="chunithm chart <song>" :params="['song=歌曲 ID 或完整歌名']" permission="public" :aliases="['chu chart']" />

查询各难度的谱面，逐个难度列出等级、定数、TAP / HOLD / SLIDE / AIR / FLICK 物量与谱师，并附带曲目封面。WORLD'S END 谱面仅有 1 档难度，定数使用星级表示。

参数为纯数字或带有 `id` 前缀时按照 ID 解析，例如 <CommandInline command="chunithm chart id1086" />。其余情况仅按照完整歌曲名称匹配。

<ChatExample
  :messages="[
    { role: 'user', text: '~chunithm chart 751' },
    {
      role: 'bot',
      lines: [
        '751 - Grievous Lady',
        {
          key: 'chunithm.message.chart',
          params: {
            diff: 'Basic',
            level: '4',
            ds: '4.0',
            tap: 205,
            hold: 144,
            slide: 168,
            air: 52,
            flick: 0,
            charter: '-',
          },
        },
      ],
    },
  ]"
/>

### `chunithm id`

<CommandUsage usage="chunithm id <id>" :params="['id=歌曲 ID']" permission="public" :aliases="['chu id']" />

按照 ID 查询歌曲，输出艺术家、分类、BPM、版本与各难度定数，并附带曲目封面。若歌曲不存在，返回未找到曲目的提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~chunithm id 751' },
    {
      role: 'bot',
      lines: [
        '751 - Grievous Lady',
        {
          key: 'chunithm.message.song',
          params: {
            artist: 'Team Grimoire vs Laur「Arcaea」',
            genre: 'VARIETY',
            bpm: 210,
            version: 'CHUNITHM AMAZON PLUS',
            level: '4.0/9.0/12.4/14.8',
          },
        },
      ],
    },
  ]"
/>

### `chunithm song`

<CommandUsage usage="chunithm song <song>" :params="['song=歌曲 ID 或完整歌名']" permission="public" :aliases="['chu song']" />

按照歌曲 ID 或完整歌曲名称查询歌曲，例如 <CommandInline command="chunithm song 1086" />。纯数字或带有 `id` 前缀的输入按照 ID 解析，其余输入按照完整歌曲名称匹配。查询结果和输出格式与 <CommandInline command="chunithm id" /> 一致。

<ChatExample
  :messages="[
    { role: 'user', text: '~chunithm song 7' },
    {
      role: 'bot',
      lines: [
        '7 - 初音ミクの消失',
        {
          key: 'chunithm.message.song',
          params: {
            artist: 'cosMo＠暴走P',
            genre: 'niconico',
            bpm: 240,
            version: 'CHUNITHM AIR',
            level: '5.0/8.0/12.0/14.5',
          },
        },
      ],
    },
  ]"
/>

### `chunithm random`

<CommandUsage usage="chunithm random [<diff+level>]" :params="['diff+level=难度与等级连写，如 紫14+']" permission="public" :aliases="['chu random']" />

按条件随机抽取一首 CHUNITHM 曲目。

说明：

- 未提供参数时从全部曲目中随机抽取，提供参数时按照难度与等级筛选。
- 参数 `<diff+level>` 连续书写，例如 `紫14+`、`14+`。
- 难度接受全称、3 字母缩写与中文名称（绿、黄、红、紫、黑），不区分大小写。CHUNITHM 的难度包含 Ultima。
- 若仅指定难度而未指定等级，或参数无法解析，返回随机抽取失败的提示。无匹配曲目时返回未找到曲目的提示。
- 此命令不支持 DX / 标准类型筛选与 `*` 无条件写法。

<ChatExample
  :log="[
    '用户：~chunithm random 紫14+',
    '机器人：33 - Blue Noise',
    '2/7/10.1/14.5',
  ]"
/>

## B30 与账号

### `chunithm b30`

<CommandUsage usage="chunithm b30 [<user>]" :params="['user=水鱼用户名或落雪好友码']" permission="public" :aliases="['chu b30']" />

生成玩家的 CHUNITHM B30 成绩图片。省略参数时查询你已绑定的账号。

说明：

- 使用水鱼数据源时，`<user>` 为水鱼用户名。
- 使用落雪数据源时，`<user>` 为落雪好友码。按好友码查询他人成绩时，实例需要配置落雪开发者令牌，未配置时仅能查询你已绑定的账号。

### `chunithm bind df`

<CommandUsage usage="chunithm bind df" permission="public" :aliases="['chu bind df']" />

绑定水鱼查分器账号。命令按照设备码流程返回授权链接，授权完成后绑定即时生效。若实例未配置水鱼 OAuth，返回未配置 `client_id` 的提示。

### `chunithm unbind df`

<CommandUsage usage="chunithm unbind df" permission="public" :aliases="['chu unbind df']" />

解除水鱼账号绑定，同时撤销授权。

### `chunithm bind lx`

<CommandUsage usage="chunithm bind lx [<auth_code>]" :params="['auth_code=落雪授权码或回调地址']" permission="public" :aliases="['chu bind lx']" />

绑定落雪咖啡屋账号。未提供参数时，命令返回授权链接，并提示使用此命令提交授权码。

参数为授权码或包含授权码的回调地址时，命令直接完成绑定。授权码无效时返回错误提示。

### `chunithm unbind lx`

<CommandUsage usage="chunithm unbind lx" permission="public" :aliases="['chu unbind lx']" />

解除落雪账号绑定。

### `chunithm switch`

<CommandUsage usage="chunithm switch (df|lx)" :params="['df|lx=目标数据源，df 为水鱼，lx 为落雪']" permission="public" :aliases="['chu switch']" />

将你的 CHUNITHM 数据源切换为水鱼（`df`）或落雪（`lx`）。目标数据源未绑定时保持当前数据源不变，并返回对应的绑定命令。

### `chunithm update`

<CommandUsage usage="chunithm update [--no-cover]" permission="superuser" :options="[{flag: '--no-cover', desc: '跳过封面下载。'}]" :aliases="['chu update']" />

从落雪重新获取曲目表与封面。指定 `--no-cover` 时跳过封面下载，仅更新曲目表。更新失败时返回失败提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~chunithm update' },
    { role: 'bot', key: 'message.success' },
  ]"
/>

## 与舞萌 DX 的差异

下表列出 CHUNITHM 与舞萌 DX 模块的主要差异：

| 方面 | CHUNITHM | 舞萌 DX |
| --- | --- | --- |
| 默认数据源 | 落雪（未配置落雪 OAuth 时使用水鱼） | 水鱼 |
| 成绩图片 | B30，附带 N20 | B50 |
| 曲目资料 | 落雪曲目表 | 水鱼曲目库 |
| 别名 | 无别名命令，`chart` 与 `song` 按照完整歌曲名称匹配 | 支持别名查询与别名库 |
| 更新内容 | 曲目表与封面 | 曲目库、别名与封面 |

与舞萌 DX 相比，CHUNITHM 不包含新曲（`new`）、别名（`alias`）、段位与进度（`grade`、`plate`、`process`）、分数线与计算（`scoreline`、`calc`）以及成绩排行榜类命令（`rank`、`score`、`scorelist`、`b50`）。

CHUNITHM 的曲目资料来自落雪咖啡屋，与舞萌 DX 的曲目库各自独立更新。
