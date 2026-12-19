---
title: CHUNITHM
order: 30
description: CHUNITHM 的命令、数据源与相对舞萌 DX 的差异。
---

# CHUNITHM

查询 CHUNITHM 曲目资料、谱面详情与 B30 成绩。除 <CommandInline command="chunithm update" /> 外，其余命令均为公开权限。

<NoticeBox type="info">

CHUNITHM 的曲目资料与封面均来自落雪咖啡屋。成绩数据默认读取落雪，若实例未配置落雪 OAuth，则改用水鱼查分器。

在舞萌 DX 中绑定的水鱼或落雪账号可直接用于 CHUNITHM。

</NoticeBox>

## 查询

### `chunithm base`

<CommandUsage usage="chunithm base <constant> [<constant_max>] [-p <page>]" :params="['constant=定数下限', 'constant_max=定数上限', 'page=页码']" permission="public" :options="[{flag: '-p <page>', desc: '指定页数，默认为 1。'}]" :aliases="['chu base']" />

按定数搜索谱面。传入 `<constant_max>` 时按区间检索，上下限写反会自动交换。定数小于或等于 0 时提示等级无效。

结果按歌曲 ID 排序，列出 ID、歌曲名称、难度、等级与定数。超过 1 页时渲染为图片发送，渲染失败则回退为纯文本并附页码提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~chunithm base 14.8' },
    { role: 'bot', lines: [{ key: 'maimai.message.base', params: { constant: '14.8' } }, '118 - 腐れ外道とチョコレゐト Ultima 14+ (14.8)'] },
  ]"
/>

### `chunithm level`

<CommandUsage usage="chunithm level <level> [-p <page>]" :params="['level=等级，如 14+', 'page=页码']" permission="public" :options="[{flag: '-p <page>', desc: '指定页数，默认为 1。'}]" :aliases="['chu level']" />

按等级（例如 `14`、`14+`）搜索谱面，无匹配时返回未找到提示。分页与输出格式同 <CommandInline command="chunithm base" />。

<ChatExample
  :messages="[
    { role: 'user', text: '~chunithm level 14+' },
    { role: 'bot', lines: [{ key: 'maimai.message.level', params: { level: '14+' } }, '7 - 初音ミクの消失 Master 14+ (14.5)'] },
  ]"
/>

### `chunithm search`

<CommandUsage usage="chunithm search <keyword> [-p <page>]" :params="['keyword=歌名或其一部分', 'page=页码']" permission="public" :options="[{flag: '-p <page>', desc: '指定页数，默认为 1。'}]" :aliases="['chu search']" />

按歌名关键词搜索曲目，仅匹配歌曲名称。无匹配时返回未找到提示，分页与输出格式同 <CommandInline command="chunithm base" />。

<ChatExample
  :messages="[
    { role: 'user', text: '~chunithm search Grievous' },
    { role: 'bot', lines: [{ key: 'maimai.message.search', params: { keyword: 'Grievous' } }, '751 - Grievous Lady'] },
  ]"
/>

### `chunithm chart`

<CommandUsage usage="chunithm chart <song>" :params="['song=歌曲 ID 或完整歌名']" permission="public" :aliases="['chu chart']" />

查看各难度的谱面信息，列出等级、定数、TAP / HOLD / SLIDE / AIR / FLICK 物量、谱师及封面。WORLD'S END 谱面仅有 1 档难度，定数以星级表示。

纯数字或带 `id` 前缀的参数按 ID 解析（例如 <CommandInline command="chunithm chart id1086" />），其余情况按完整歌曲名称精确匹配。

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

按 ID 查询曲目，输出艺术家、分类、BPM、版本、各难度定数及封面。曲目不存在时返回未找到提示。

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

按歌曲 ID 或完整歌名查询（例如 <CommandInline command="chunithm song 1086" />）。纯数字或带 `id` 前缀的输入视为 ID，其余按完整歌名匹配。输出格式同 <CommandInline command="chunithm id" />。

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

随机抽取 1 首 CHUNITHM 曲目。

- 省略参数时从全曲库抽取，传入 `<diff+level>`（例如 `紫14+`、`14+`）时按难度与等级筛选。
- 难度支持全称、3 字母缩写及中文简称（绿、黄、红、紫、黑），不区分大小写，包含 Ultima 难度。
- 仅写难度未写等级或参数无法解析时，提示抽取失败。无符合条件的曲目时返回未找到提示。
- 不支持 DX / 标准类型筛选与 `*` 无条件写法。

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

生成 CHUNITHM B30 成绩图片。省略 `<user>` 时查询已绑定的账号。

- 水鱼数据源：`<user>` 填写水鱼用户名。
- 落雪数据源：`<user>` 填写落雪好友码。查询他人成绩需要实例配置落雪开发者令牌，否则仅能查询本人绑定账号。

### `chunithm bind df`

<CommandUsage usage="chunithm bind df" permission="public" :aliases="['chu bind df']" />

通过设备码流程绑定水鱼查分器账号，返回授权链接，授权后立即生效。实例未配置水鱼 OAuth 时提示缺少 `client_id`。

### `chunithm unbind df`

<CommandUsage usage="chunithm unbind df" permission="public" :aliases="['chu unbind df']" />

解除水鱼账号绑定并撤销授权。

### `chunithm bind lx`

<CommandUsage usage="chunithm bind lx [<auth_code>]" :params="['auth_code=落雪授权码或回调地址']" permission="public" :aliases="['chu bind lx']" />

绑定落雪咖啡屋账号。省略参数时返回授权链接并提示回填授权码。传入授权码或含授权码的回调地址时直接完成绑定，无效则提示错误。

### `chunithm unbind lx`

<CommandUsage usage="chunithm unbind lx" permission="public" :aliases="['chu unbind lx']" />

解除落雪账号绑定。

### `chunithm switch`

<CommandUsage usage="chunithm switch (df|lx)" :params="['df|lx=目标数据源，df 为水鱼，lx 为落雪']" permission="public" :aliases="['chu switch']" />

切换 CHUNITHM 数据源为水鱼（`df`）或落雪（`lx`）。目标数据源未绑定时维持原设置，并返回对应绑定命令。

### `chunithm update`

<CommandUsage usage="chunithm update [--no-cover]" permission="superuser" :options="[{flag: '--no-cover', desc: '跳过封面下载。'}]" :aliases="['chu update']" />

从落雪重新拉取曲目表与封面。加 `--no-cover` 时跳过封面下载，失败则返回错误提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~chunithm update' },
    { role: 'bot', key: 'message.success' },
  ]"
/>

## 与舞萌 DX 的差异

CHUNITHM 与舞萌 DX 的主要区别如下：

| 方面 | CHUNITHM | 舞萌 DX |
| --- | --- | --- |
| 默认数据源 | 落雪（未配置落雪 OAuth 时使用水鱼） | 水鱼 |
| 成绩图片 | B30，附带 N20 | B50 |
| 曲目资料 | 落雪曲目表 | 水鱼曲目库 |
| 别名 | 无别名命令，`chart` 与 `song` 按照完整歌曲名称匹配 | 支持别名查询与别名库 |
| 更新内容 | 曲目表与封面 | 曲目库、别名与封面 |

CHUNITHM 不提供新曲（`new`）、别名（`alias`）、段位与进度（`grade`、`plate`、`process`）、分数线与计算（`scoreline`、`calc`）以及成绩排行榜类命令（`rank`、`score`、`scorelist`、`b50`）。

曲目资料直接来自落雪咖啡屋，独立于舞萌 DX 的曲目库更新。
