---
hero:
  image: /module-maimai/assets/maimai.jpg
  alt: maimai 游戏画面
  tagline: 查询舞萌 DX 与 CHUNITHM 的曲目、成绩、B50/B30 与评级进度。
  fit: cover
---

# maimai

此模块用于查询舞萌 DX 与 CHUNITHM 的曲目资料、谱面成绩、B50/B30、名牌板、段位与评级进度。此模块同时支持绑定水鱼查分器与落雪咖啡屋账号。

除特别标注外，命令对所有用户开放。曲目类命令无需绑定账号，成绩类命令会按玩家当前选择的数据源访问水鱼或落雪，使用前需要先绑定对应账号。

难度参数接受全称、3 字母缩写与中文名称（绿、黄、红、紫、白），不区分大小写。

首次使用可按以下步骤快速开始：

1. 查询曲目、谱面、定数与等级无需绑定账号，可直接使用 <CommandInline command="maimai song" />、<CommandInline command="maimai base" /> 或 <CommandInline command="maimai level" />。
2. 查询 B50、单曲成绩与名牌板进度前，请先通过 <CommandInline command="maimai bind df" />（水鱼）或 <CommandInline command="maimai bind lx" />（落雪）绑定查分器账号。
3. 若习惯使用自然语言提问，你可以直接发送“是什么歌”“有什么分”等句式。完整规则参见[正则句式](regex.md)。

## 查询

### `maimai base`

<CommandUsage usage="maimai base <constant> [<constant_max>] [-p <page>]" :params="['constant=定数下限', 'constant_max=定数上限，省略时只查单一定数', 'page=页码，默认为 1']" permission="public" :options="[{flag: '-p', desc: '指定页数，默认为 1。'}]" :aliases="['mai base']" />

按定数或定数范围搜索谱面。`<constant>` 为定数下限，`<constant_max>` 可以省略。定数必须大于 0。

范围顺序相反时，机器人以较小值作为下限，并提示实际区间。若结果超过 1 页，以图片形式输出。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai base 15' },
    { role: 'bot', lines: [{ key: 'maimai.message.base', params: { constant: '15.0' } }, '834 - PANDORA PARADOXXX [Re:MASTER] 15 (15.0)', '11663 - 系ぎて (DX) [Re:MASTER] 15 (15.0)'] },
  ]"
/>

### `maimai level`

<CommandUsage usage="maimai level <level> [-p <page>]" :params="['level=等级，如 13+ 或 15', 'page=页码，默认为 1']" permission="public" :options="[{flag: '-p', desc: '指定页数，默认为 1。'}]" :aliases="['mai level']" />

按照等级搜索谱面。`<level>` 可选 `1` 至 `15`，带加号的等级仅有 `7+` 至 `14+`。若结果超过 1 页，以图片形式输出。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai level 14+' },
    { role: 'bot', lines: [{ key: 'maimai.message.level', params: { level: '14+' } }, '22 - In Chaos [Re:MASTER] 14+ (14.8)'] },
  ]"
/>

### `maimai new`

<CommandUsage usage="maimai new [-p <page>]" :params="['page=页码，默认为 1']" permission="public" :options="[{flag: '-p', desc: '指定页数，默认为 1。'}]" :aliases="['mai new']" />

查看当前版本的新曲。结果超过 1 页时，以图片形式输出。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai new' },
    { role: 'bot', lines: [{ key: 'maimai.message.new' }, '1736 - プリズム△▽リズム', '1819 - AFTER PANDORA'] },
  ]"
/>

### `maimai search`

<CommandUsage usage="maimai search <keyword> [-p <page>]" :params="['keyword=歌名或其中的一部分', 'page=页码，默认为 1']" permission="public" :options="[{flag: '-p', desc: '指定页数，默认为 1。'}]" :aliases="['mai search']" />

按照歌曲名称搜索曲目，`<keyword>` 可以仅提供歌曲名称的一部分。搜索仅匹配歌曲名称。

若结果超过 1 页，以图片形式输出。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai search PANDORA' },
    { role: 'bot', lines: [{ key: 'maimai.message.search', params: { keyword: 'PANDORA' } }, '834 - PANDORA PARADOXXX', '1819 - AFTER PANDORA'] },
  ]"
/>

### `maimai id`

<CommandUsage usage="maimai id <id>" :params="['id=歌曲 ID，可加 id 前缀']" permission="public" :aliases="['mai id']" />

按照 `<id>` 查询歌曲信息与各难度定数。若 `<id>` 大于 100000，则按照宴会场曲目处理，读取宴会场资料并附带评语输出。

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

按照 ID、歌曲名称或别名查询歌曲信息与各难度定数。`<id_or_alias>` 携带 `id` 前缀时直接按 ID 查询，其余情况会同时按歌曲名称、数字 ID 与别名匹配。

匹配到多首歌曲时返回候选列表，并提示在命令后补充 ID 重新查询。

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

查询各难度谱面的物量、定数与谱师。`<id_or_alias>` 的解析方式与 <CommandInline command="maimai song" /> 相同。宴会场曲目会输出评语、推荐玩家数量与物量（双人谱面同时列出左右物量）。

匹配到多首歌曲时返回候选列表，并提示在命令后补充 ID 重新查询。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai chart id834' },
    { role: 'bot', lines: ['834 - PANDORA PARADOXXX', { key: 'maimai.message.chart.sd', params: { diff: 'Basic', level: '7+', ds: '7.7', tap: 257, hold: 29, slide: 15, brk: 6 } }] },
  ]"
/>

### `maimai alias`

<CommandUsage usage="maimai alias <sid>" :params="['sid=歌曲 ID，可加 id 前缀']" permission="public" :aliases="['mai alias']" />

查询歌曲的别名。`<sid>` 为歌曲 ID，可以添加 `id` 前缀。别名达到 20 条时以图片形式输出。

### `maimai random`

<CommandUsage usage="maimai random" permission="public" :aliases="['mai random']" />

从全部曲目中随机抽取一首歌曲，返回歌曲信息与各难度的定数。

<ChatExample
  :log="[
    '用户：~maimai random',
    '机器人：11810 - ATLAS RUSH (DX)',
    '5.0/7.8/12.6/14.7',
  ]"
/>

### `maimai random <diff+level>`

<CommandUsage usage="maimai random <diff+level> [<dx_type>]" :params="['diff+level=难度与等级组合，如紫14+，* 为不限', 'dx_type=谱面类型 dx 或 sd，也可写中文']" permission="public" :aliases="['mai random']" />

按照难度、等级与类型随机抽取曲目。`<diff+level>` 连续书写，例如 `紫14+`、`14+`，输入 `*` 表示不限制难度与等级。`<dx_type>` 取值为 `dx`、`sd`、`标准` 或 `標準`，未填写时不筛选类型。

条件无法解析或无匹配曲目时返回失败提示。

<ChatExample
  :log="[
    '用户：~maimai random 紫14+ dx',
    '机器人：11026 - TEmPTaTiON (DX)',
    '6.0/8.5/12.6/14.7',
  ]"
/>

### `maimai scoreline`

<CommandUsage usage="maimai scoreline <id_or_alias> <diff>" :params="['id_or_alias=歌曲 ID 或歌名、别名', 'diff=谱面难度全称、缩写或中文']" permission="public" :aliases="['mai scoreline']" />

查询谱面分数线，输出 101% 的目标分数表，以及单个 BREAK 取值为 2550 与 2000 时的换算关系。`<diff>` 接受难度全称、3 字母缩写与中文名称。谱面不存在时返回未找到谱面的提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai scoreline id834 Master' },
    { role: 'bot', lines: ['834 - PANDORA PARADOXXX [Master]', { key: 'maimai.message.scoreline', params: { b2t_2550_great: '0.316', b2t_2000_great: '5.759' } }] },
  ]"
/>

### `maimai calc`

<CommandUsage usage="maimai calc <base> <score>" :params="['base=谱面定数', 'score=达成率，如 100.5']" permission="public" :aliases="['mai calc']" />

按照谱面定数与达成率计算单曲 Rating。`<base>` 为定数，`<score>` 为达成率。

<ChatExample
  :log="[
    '用户：~maimai calc 13.9 100.5',
    '机器人：312',
  ]"
/>

### `maimai grade`

<CommandUsage usage="maimai grade <grade>" :params="['grade=段位名称，如十段、真初段']" permission="public" :aliases="['mai grade']" />

查询段位认定列表。`<grade>` 支持普通段位、真段位与 EXPERT / MASTER 各级，例如 `十段`、`真初段`、`MASTER超上级`。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai grade 十段' },
    { role: 'bot', key: 'maimai.message.grade', params: { grade: '十段', content: '840 - Imperishable Night 2006 (2016 Refine) [Master] 13+\n11207 - Ether Strike (DX) [Master] 13+', life: 900, condition: 'GREAT-2/GOOD-2/MISS-5/CLEAR+30' } },
  ]"
/>

## 成绩与绑定

### `maimai b50`

<CommandUsage usage="maimai b50 [<user>]" :params="['user=水鱼用户名或落雪好友码']" permission="public" :aliases="['mai b50']" />

查询玩家的 B50 列表并生成图片。

数据源为水鱼时，`<user>` 为查分器用户名。省略该参数时，命令查询已绑定的账号。在 QQ 平台未绑定账号时，命令按照 QQ 号查询。

数据源为落雪时，`<user>` 为好友码。省略该参数时，命令使用已绑定账号的令牌。

### `maimai score`

<CommandUsage usage="maimai score <id_or_alias>" :params="['id_or_alias=歌曲 ID 或歌名、别名']" permission="public" :aliases="['mai score']" />

查询已绑定账号在该曲目各难度的成绩。`<id_or_alias>` 的解析方式与 <CommandInline command="maimai song" /> 相同。

### `maimai plate`

<CommandUsage usage="maimai plate <plate> [-l]" :params="['plate=名牌板名称，如舞神']" permission="public" :options="[{flag: '-l', desc: '输出完成表图片。'}]" :aliases="['mai plate']" />

查看已绑定账号的名牌板完成进度。`<plate>` 按照游戏内的名牌板名称填写，例如“舞神”。指定 `-l` 时输出完成表图片。

真将以及除“霸者”与“覇者”以外的“者”类名牌板均不支持查询。

### `maimai process`

<CommandUsage usage="maimai process <level> <goal> [-l]" :params="['level=等级，如 13+ 或 15', 'goal=目标评价，如 AP 或 FDX+']" permission="public" :options="[{flag: '-l', desc: '输出完成表图片。'}]" :aliases="['mai process']" />

查看玩家在指定等级的目标评价完成进度。`<level>` 可选 `1` 至 `15`，带加号的等级为 `7+` 至 `14+`。

`<goal>` 支持评级（`A` 至 `SSS+`）、连击标记（`FC`/`FC+`/`AP`/`AP+`）或同步标记（`SYNC`/`FS`/`FS+`/`FDX`/`FDX+`）。指定 `-l` 时输出完成表图片。

### `maimai scorelist`

<CommandUsage usage="maimai scorelist <level> [-p <page>]" :params="['level=等级，如 13+ 或 15', 'page=页码，默认为 1']" permission="public" :options="[{flag: '-p', desc: '指定页数。'}]" :aliases="['mai scorelist']" />

查看已绑定账号在指定等级的分数列表。若 `-p` 参数非数字，机器人按照第 1 页处理。

### `maimai rank`

<CommandUsage usage="maimai rank" permission="public" :aliases="['mai rank']" />

查看水鱼的全服分数排行榜。数据源为落雪时，机器人返回提示信息，并提供切换回水鱼数据源的命令。

### `maimai bind df`

<CommandUsage usage="maimai bind df" permission="public" :aliases="['mai bind df']" />

通过设备码流程绑定水鱼（Diving-Fish）查分器账号。机器人发送授权链接后，会等待你在浏览器中完成授权。该绑定同时适用于 CHUNITHM。

### `maimai unbind df`

<CommandUsage usage="maimai unbind df" permission="public" :aliases="['mai unbind df']" />

解除水鱼账号绑定，同时撤销授权。

### `maimai bind lx`

<CommandUsage usage="maimai bind lx [<auth_code>]" :params="['auth_code=落雪授权码或回调地址']" permission="public" :aliases="['mai bind lx']" />

通过授权码流程绑定落雪咖啡屋查分器账号。未提供参数时，命令返回授权链接。你在浏览器中完成授权后，请将授权码或回调地址作为 `<auth_code>` 再次执行此命令。

### `maimai unbind lx`

<CommandUsage usage="maimai unbind lx" permission="public" :aliases="['mai unbind lx']" />

解除落雪账号绑定。

## 设置与维护

### `maimai switch`

<CommandUsage usage="maimai switch (df|lx)" :params="['df|lx=目标数据源，df 为水鱼，lx 为落雪']" permission="public" :aliases="['mai switch']" />

将你的数据源切换为水鱼（`df`）或落雪（`lx`）。目标数据源未绑定时返回对应的绑定命令。

### `maimai update`

<CommandUsage usage="maimai update [--no-cover]" permission="superuser" :options="[{flag: '--no-cover', desc: '跳过曲绘下载。'}]" :aliases="['mai update']" />

更新曲目库与别名库，默认同时下载曲目封面。指定 `--no-cover` 时跳过封面下载，失败时返回更新失败提示。

每日 0 点的定时任务仅更新别名。

<ChatExample
  :messages="[
    { role: 'user', text: '~maimai update' },
    { role: 'bot', key: 'message.success' },
  ]"
/>

## 正则句式

机器人会自动识别并查询以“是什么歌”结尾的消息。`<ID 或别名>是什么歌` 支持按歌曲 ID（可添加 `id` 前缀）、歌曲名称或别名查询歌曲信息。

同类句式还包括“有什么别名”“有什么分”“段位表”“进度”与“完成表”。完整句式参见[正则句式](regex.md)。

## CHUNITHM

关于 CHUNITHM 的命令、数据源及其与舞萌 DX 的差异，请参见 [CHUNITHM](chunithm.md)。
