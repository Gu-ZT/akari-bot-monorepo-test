---
hero:
  image: /module-maimai/assets/maimai.jpg
  alt: maimai 游戏画面
  tagline: 查询舞萌 DX 与 CHUNITHM 的曲目、成绩、B50/B30 与评级进度。
  fit: cover
---

# maimai

查询舞萌 DX 与 CHUNITHM 的曲目资料、谱面定数、段位、B50/B30、单曲成绩及名牌板进度，支持水鱼查分器与落雪咖啡屋 2 套数据源。

除特别标注外，所有命令均对全部用户开放。曲目类命令开箱即用。成绩与进度类命令按当前选中的数据源读取数据，需先绑定水鱼（<CommandInline command="maimai bind df" />）或落雪（<CommandInline command="maimai bind lx" />）账号。

- 难度参数接受全称、3 字母缩写及中文名称（绿、黄、红、紫、白），不区分大小写。
- <CommandInline command="maimai base" />、<CommandInline command="maimai level" />、<CommandInline command="maimai new" /> 与 <CommandInline command="maimai search" /> 的结果超过 1 页时自动转为图片输出。
- 习惯用自然语言提问时，可直接发送“是什么歌”“有什么分”等句式，完整规则参见[正则句式](regex.md)。

## 查询

### `maimai base`

<CommandUsage usage="maimai base <constant> [<constant_max>] [-p <page>]" :params="['constant=定数下限', 'constant_max=定数上限，省略时只查单一定数', 'page=页码，默认为 1']" permission="public" :options="[{flag: '-p', desc: '指定页数，默认为 1。'}]" :aliases="['mai base']" />

按定数或区间搜索谱面，定数必须大于 0。省略上限时查询单一定数。下限大于上限时自动对调区间，并在结果中提示实际范围。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai base 15' },
    { role: 'bot', lines: [{ key: 'maimai.message.base', params: { constant: '15.0' } }, '834 - PANDORA PARADOXXX [Re:MASTER] 15 (15.0)', '11663 - 系ぎて (DX) [Re:MASTER] 15 (15.0)'] },
  ]"
/>

### `maimai level`

<CommandUsage usage="maimai level <level> [-p <page>]" :params="['level=等级，如 13+ 或 15', 'page=页码，默认为 1']" permission="public" :options="[{flag: '-p', desc: '指定页数，默认为 1。'}]" :aliases="['mai level']" />

按等级筛选谱面。`<level>` 取值为 `1` 至 `15`，带 `+` 的等级仅包括 `7+` 至 `14+`。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai level 14+' },
    { role: 'bot', lines: [{ key: 'maimai.message.level', params: { level: '14+' } }, '22 - In Chaos [Re:MASTER] 14+ (14.8)'] },
  ]"
/>

### `maimai new`

<CommandUsage usage="maimai new [-p <page>]" :params="['page=页码，默认为 1']" permission="public" :options="[{flag: '-p', desc: '指定页数，默认为 1。'}]" :aliases="['mai new']" />

列出当前版本的新增曲目。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai new' },
    { role: 'bot', lines: [{ key: 'maimai.message.new' }, '1736 - プリズム△▽リズム', '1819 - AFTER PANDORA'] },
  ]"
/>

### `maimai search`

<CommandUsage usage="maimai search <keyword> [-p <page>]" :params="['keyword=歌名或其中的一部分', 'page=页码，默认为 1']" permission="public" :options="[{flag: '-p', desc: '指定页数，默认为 1。'}]" :aliases="['mai search']" />

按关键词检索歌曲名称，支持输入名称片段。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai search PANDORA' },
    { role: 'bot', lines: [{ key: 'maimai.message.search', params: { keyword: 'PANDORA' } }, '834 - PANDORA PARADOXXX', '1819 - AFTER PANDORA'] },
  ]"
/>

### `maimai id`

<CommandUsage usage="maimai id <id>" :params="['id=歌曲 ID，可加 id 前缀']" permission="public" :aliases="['mai id']" />

按数字 ID 查询歌曲信息与各难度定数。ID 大于 100000 时按宴会场曲目处理，读取宴会场资料并附带评语输出。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai id 834' },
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

### `maimai song`

<CommandUsage usage="maimai song <id_or_alias>" :params="['id_or_alias=歌曲 ID 或歌名、别名']" permission="public" :aliases="['mai song']" />

按 ID、歌曲名称或别名查询歌曲信息与各难度定数。参数带 `id` 前缀时直接按 ID 查询，其余情况会同时匹配歌曲名称、数字 ID 与别名。命中多首歌曲时返回候选列表，并提示补充 ID 重新查询。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai song id11207' },
    {
      role: 'bot',
      lines: [
        '11207 - Ether Strike (DX)',
        {
          key: 'maimai.message.song',
          params: {
            artist: 'Akira Complex',
            genre: 'GAME & VARIETY',
            bpm: 156,
            version: 'maimai でらっくす Splash',
            level: '4.0/7.7/10.8/13.9',
          },
        },
      ],
    },
  ]"
/>

### `maimai chart`

<CommandUsage usage="maimai chart <id_or_alias>" :params="['id_or_alias=歌曲 ID 或歌名、别名']" permission="public" :aliases="['mai chart']" />

查看各难度谱面的物量、定数与谱师，参数解析规则与 <CommandInline command="maimai song" /> 相同。宴会场曲目会输出评语、推荐玩家数量与物量（双人谱面同时列出左右物量）。命中多首歌曲时返回候选列表，并提示补充 ID 重新查询。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai chart id834' },
    { role: 'bot', lines: ['834 - PANDORA PARADOXXX', { key: 'maimai.message.chart.sd', params: { diff: 'Basic', level: '7+', ds: '7.7', tap: 257, hold: 29, slide: 15, brk: 6 } }] },
  ]"
/>

### `maimai alias`

<CommandUsage usage="maimai alias <sid>" :params="['sid=歌曲 ID，可加 id 前缀']" permission="public" :aliases="['mai alias']" />

查询歌曲别名，`<sid>` 支持加 `id` 前缀。别名达到 20 条时转为图片输出。

### `maimai random`

<CommandUsage usage="maimai random" permission="public" :aliases="['mai random']" />

从全部曲目中随机抽取一首，返回歌曲信息与各难度定数。

<ChatExample
  :log="[
    '用户：~maimai random',
    '机器人：11810 - ATLAS RUSH (DX)',
    '5.0/7.8/12.6/14.7',
  ]"
/>

### `maimai random <diff+level>`

<CommandUsage usage="maimai random <diff+level> [<dx_type>]" :params="['diff+level=难度与等级组合，如紫14+，* 为不限', 'dx_type=谱面类型 dx 或 sd，也可写中文']" permission="public" :aliases="['mai random']" />

按难度、等级与谱面类型随机抽歌。`<diff+level>` 连续书写（例如 `紫14+`、`14+`），填入 `*` 表示不限难度与等级。`<dx_type>` 接受 `dx`、`sd`、`标准` 或 `標準`，省略时不筛选类型。条件无法解析或无匹配曲目时返回失败提示。

<ChatExample
  :log="[
    '用户：~maimai random 紫14+ dx',
    '机器人：11026 - TEmPTaTiON (DX)',
    '6.0/8.5/12.6/14.7',
  ]"
/>

### `maimai scoreline`

<CommandUsage usage="maimai scoreline <id_or_alias> <diff>" :params="['id_or_alias=歌曲 ID 或歌名、别名', 'diff=谱面难度全称、缩写或中文']" permission="public" :aliases="['mai scoreline']" />

计算谱面分数线，输出 101% 目标分数表及单个 BREAK 为 2550 与 2000 时的换算关系。谱面不存在时返回未找到谱面的提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai scoreline id834 Master' },
    { role: 'bot', lines: ['834 - PANDORA PARADOXXX [Master]', { key: 'maimai.message.scoreline', params: { b2t_2550_great: '0.316', b2t_2000_great: '5.759' } }] },
  ]"
/>

### `maimai calc`

<CommandUsage usage="maimai calc <base> <score>" :params="['base=谱面定数', 'score=达成率，如 100.5']" permission="public" :aliases="['mai calc']" />

根据谱面定数与达成率计算单曲 Rating。

<ChatExample
  :log="[
    '用户：~maimai calc 13.9 100.5',
    '机器人：312',
  ]"
/>

### `maimai grade`

<CommandUsage usage="maimai grade <grade>" :params="['grade=段位名称，如十段、真初段']" permission="public" :aliases="['mai grade']" />

查询段位认定曲目与通关条件，覆盖普通段位、真段位及 EXPERT / MASTER 各级（例如 `十段`、`真初段`、`MASTER超上级`）。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai grade 十段' },
    { role: 'bot', key: 'maimai.message.grade', params: { grade: '十段', content: '840 - Imperishable Night 2006 (2016 Refine) [Master] 13+\n11207 - Ether Strike (DX) [Master] 13+', life: 900, condition: 'GREAT-2/GOOD-2/MISS-5/CLEAR+30' } },
  ]"
/>

## 成绩与绑定

### `maimai b50`

<CommandUsage usage="maimai b50 [<user>]" :params="['user=水鱼用户名或落雪好友码']" permission="public" :aliases="['mai b50']" />

生成玩家的 B50 图片。省略 `<user>` 时默认查询已绑定账号：

- 水鱼数据源：`<user>` 为查分器用户名。QQ 平台未绑定账号时按 QQ 号查询。
- 落雪数据源：`<user>` 为好友码。省略时使用已绑定账号的令牌。

### `maimai score`

<CommandUsage usage="maimai score <id_or_alias>" :params="['id_or_alias=歌曲 ID 或歌名、别名']" permission="public" :aliases="['mai score']" />

查询已绑定账号在指定曲目各难度的成绩，`<id_or_alias>` 解析规则与 <CommandInline command="maimai song" /> 相同。

### `maimai plate`

<CommandUsage usage="maimai plate <plate> [-l]" :params="['plate=名牌板名称，如舞神']" permission="public" :options="[{flag: '-l', desc: '输出完成表图片。'}]" :aliases="['mai plate']" />

查看已绑定账号的名牌板完成进度，`<plate>` 填写游戏内的名牌板名称（例如“舞神”）。指定 `-l` 时输出完成表图片。

真将，以及除“霸者”“覇者”外的“者”类名牌板均不支持查询。

### `maimai process`

<CommandUsage usage="maimai process <level> <goal> [-l]" :params="['level=等级，如 13+ 或 15', 'goal=目标评价，如 AP 或 FDX+']" permission="public" :options="[{flag: '-l', desc: '输出完成表图片。'}]" :aliases="['mai process']" />

统计指定等级的目标评价完成进度。`<level>` 取值 `1` 至 `15`（含 `7+` 至 `14+`），`<goal>` 接受评级（`A` 至 `SSS+`）、连击标记（`FC`/`FC+`/`AP`/`AP+`）或同步标记（`SYNC`/`FS`/`FS+`/`FDX`/`FDX+`）。指定 `-l` 时输出完成表图片。

### `maimai scorelist`

<CommandUsage usage="maimai scorelist <level> [-p <page>]" :params="['level=等级，如 13+ 或 15', 'page=页码，默认为 1']" permission="public" :options="[{flag: '-p', desc: '指定页数。'}]" :aliases="['mai scorelist']" />

列出已绑定账号在指定等级的分数清单。`-p` 传入非数字时按第 1 页处理。

### `maimai rank`

<CommandUsage usage="maimai rank" permission="public" :aliases="['mai rank']" />

查看水鱼全服分数排行榜。当前数据源为落雪时，机器人会提示切换回水鱼的命令。

### `maimai bind df`

<CommandUsage usage="maimai bind df" permission="public" :aliases="['mai bind df']" />

通过设备码流程绑定水鱼（Diving-Fish）查分器账号，机器人发送授权链接后等待你在浏览器中完成授权。该绑定与 CHUNITHM 共用。

### `maimai unbind df`

<CommandUsage usage="maimai unbind df" permission="public" :aliases="['mai unbind df']" />

解除水鱼账号绑定并撤销授权。

### `maimai bind lx`

<CommandUsage usage="maimai bind lx [<auth_code>]" :params="['auth_code=落雪授权码或回调地址']" permission="public" :aliases="['mai bind lx']" />

通过授权码流程绑定落雪咖啡屋查分器账号。不带参数执行会返回授权链接，在浏览器完成授权后，将授权码或回调地址传入 `<auth_code>` 再次执行即可完成绑定。

### `maimai unbind lx`

<CommandUsage usage="maimai unbind lx" permission="public" :aliases="['mai unbind lx']" />

解除落雪账号绑定。

## 设置与维护

### `maimai switch`

<CommandUsage usage="maimai switch (df|lx)" :params="['df|lx=目标数据源，df 为水鱼，lx 为落雪']" permission="public" :aliases="['mai switch']" />

切换个人数据源至水鱼（`df`）或落雪（`lx`）。目标数据源未绑定时会返回对应的绑定命令。

### `maimai update`

<CommandUsage usage="maimai update [--no-cover]" permission="superuser" :options="[{flag: '--no-cover', desc: '跳过曲绘下载。'}]" :aliases="['mai update']" />

同步曲目库与别名库，默认同时下载曲目封面。传入 `--no-cover` 可跳过封面下载，更新失败时返回失败提示。

每日 0 点的定时任务仅更新别名。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai update' },
    { role: 'bot', key: 'message.success' },
  ]"
/>

## 正则句式

除带前缀命令外，机器人也直接识别以“是什么歌”“有什么别名”“有什么分”“段位表”“进度”“完成表”等结尾的消息。例如 `<ID 或别名>是什么歌` 会按 ID（可加 `id` 前缀）、歌曲名称或别名查询歌曲信息。完整规则参见[正则句式](regex.md)。

## CHUNITHM

CHUNITHM 命令、数据源及其与舞萌 DX 的差异参见 [CHUNITHM](chunithm.md)。
