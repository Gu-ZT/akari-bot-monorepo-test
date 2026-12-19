---
title: 正则句式
order: 20
description: 自然语言句式的触发方式、查询内容与账号要求。
---

# 正则句式

正则句式无需命令前缀，直接匹配聊天消息。

句式中的常用字同时接受简体与繁体写法，例如“什么 / 什麼”“进度 / 進度”。所有句式均对所有用户开放。

<ModuleAlias names="mai_regex, maimai_regex" />

<NoticeBox type="info">

曲目信息、别名、随机歌曲与段位资料无需绑定账号。成绩、进度与名牌板句式会读取玩家当前选择的数据源，因此必须先绑定水鱼查分器（<CommandInline command="maimai bind df" />）或落雪咖啡屋（<CommandInline command="maimai bind lx" />）账号。

</NoticeBox>

## 曲目与别名

### `<ID或别名>是什么歌`

<CommandUsage usage="<ID或别名>是什么歌" :params="['ID或别名=歌曲数字 ID 或别名，可带 id 前缀']" permission="public" type="regex" />

查询歌曲的艺术家、分类、BPM、版本与难度。输入以 `id` 开头时直接按 ID 解析，其余情况会同时按歌曲名称、数字 ID 与别名匹配。匹配到多首歌曲时返回候选列表。

此查询无需绑定账号，结果与 <CommandInline command="maimai song" /> 一致。常见写法包括 `834是什么歌`、`id834是什么歌` 与 `PANDORA PARADOXXX是什么歌`。

<ChatExample
  :messages="[
    { role: 'user', text: '834是什么歌' },
    {
      role: 'bot',
      lines: [
        '834 - PANDORA PARADOXXX',
        {
          key: 'maimai.message.song',
          params: {
            artist: '削除',
            genre: 'maimai',
            bpm: 150,
            version: 'maimai FiNALE',
            level: '7.7/11.5/13.9/14.9/15.0',
          },
        },
      ],
    },
  ]"
/>

### `<ID>有什么别名`

<CommandUsage usage="<ID>有什么别名" :params="['ID=歌曲数字 ID，可带 id 前缀']" permission="public" type="regex" />

查询歌曲的别名列表。ID 主体必须为数字，支持添加 `id` 前缀。

别名库通过 <CommandInline command="maimai update" /> 更新，尚未更新时机器人会提示先更新。常见写法包括 `834有什么别名` 与 `id834有什麼別名`。

## 成绩与进度

### `<ID或别名>有什么分`

<CommandUsage usage="<ID或别名>有什么分" :params="['ID或别名=歌曲数字 ID 或别名，可带 id 前缀']" permission="public" type="regex" />

查询已绑定账号在该曲目各难度的成绩，包含达成率、评级、连击与同步标记。

说明：

- ID 支持添加 `id` 前缀，别名匹配到多首歌曲时返回候选列表。
- 查询对象固定为你已绑定的账号，未绑定时返回对应的绑定命令。
- 成绩按照你当前选择的数据源读取。

### `<等级> <目标>进度`

<CommandUsage usage="<等级> <目标>进度" :params="['等级=等级，如 14+', '目标=评价目标，如 SSS+']" permission="public" type="regex" />

查看已绑定账号在指定等级的目标评价进度，返回文本摘要，例如 `14+ SSS+进度`。等级取值范围为 `1` 到 `15`。

目标支持评级（`A` 至 `SSS+`）、连击标记（`FC`/`FC+`/`AP`/`AP+`）或同步标记（`SYNC`/`FS`/`FS+`/`FDX`/`FDX+`）。

### `<等级> <目标>完成表`

<CommandUsage usage="<等级> <目标>完成表" :params="['等级=等级，如 14+', '目标=评价目标，如 SSS+']" permission="public" type="regex" />

该句式与 `<等级> <目标>进度` 的筛选条件一致，返回图片形式的完成表，例如 `14+ SSS+完成表`。

### `<名牌板>进度`

<CommandUsage usage="<名牌板>进度" :params="['名牌板=游戏内名牌板名称']" permission="public" type="regex" />

该句式用于查看已绑定账号的名牌板完成情况，返回文本摘要，例如 `舞神进度`。`<名牌板>` 为游戏内展示的名牌板名称。

### `<名牌板>完成表`

<CommandUsage usage="<名牌板>完成表" :params="['名牌板=游戏内名牌板名称']" permission="public" type="regex" />

该句式与 `<名牌板>进度` 的筛选条件一致，返回图片形式的完成表，例如 `霸者完成表`。

## 随机与段位

### `随个[dx|标准][颜色]<等级>`

<CommandUsage usage="随个[dx|标准][颜色]<等级>" :params="['等级=等级，如 14+']" permission="public" type="regex" />

按照条件随机抽取一首歌曲。

说明：

- 类型支持填写 `dx`、`sd`、`标准` 或 `標準`，省略时不筛选类型。
- 颜色支持填写绿、黄、红、紫、白，省略时不筛选难度。
- 必须指定等级参数，类型与颜色均可以省略。
- 常见写法包括 `随个14+`、`随个dx紫14+` 与 `随个标准13`。
- 该句式不支持 <CommandInline command="maimai random" /> 的 `*` 无条件写法。

<ChatExample
  :log="[
    '用户：随个dx紫14+',
    '机器人：11102 - 封焔の135秒 (DX)',
    '5.0/8.8/12.7/14.8',
  ]"
/>

### `<段位>段位[认定][列]表`

<CommandUsage usage="<段位>段位[认定][列]表" :params="['段位=段位名称，如十段']" permission="public" type="regex" />

查询段位认定的曲目与通关条件。段位资料随模块安装包分发，查询时直接读取本机资料。段位支持普通段位、真段位以及 EXPERT / MASTER 各级，输入时必须使用资料中记录的标准名称。

常见写法包括 `十段段位表`、`真初段段位认定表` 与 `MASTER超上级段位列表`。

<ChatExample
  :messages="[
    { role: 'user', text: '真初段段位表' },
    { role: 'bot', key: 'maimai.message.grade', params: { grade: '真初段', content: '11010 - STARTLINER (DX) [Master] 11+\n11133 - Catch the Wave (DX) [Master] 12', life: 50, condition: 'GREAT-2/GOOD-3/MISS-5/CLEAR+10' } },
  ]"
/>

## 匹配说明

- 正则表达式从消息开头匹配。歌曲名称、名牌板或段位前后请勿附加其他文本。例如发送“请问 834 是什么歌”时，机器人会将“请问 834”视为歌曲名称解析。
- `<ID>有什么别名` 句式中的 ID 主体仅接受纯数字。
- 成绩、进度与名牌板句式仅查询已绑定的账号，未绑定时机器人会返回对应的绑定命令。B50 查询不支持正则触发，请使用 <CommandInline command="maimai b50" />。
- 歌曲名称与别名匹配不区分大小写。

<NoticeBox type="warning">

正则句式未设置命令前缀，任何匹配到的消息均会触发查询。若目标平台不允许读取全部消息，或不需要自然语言触发，仅使用命令形式即可。

</NoticeBox>
