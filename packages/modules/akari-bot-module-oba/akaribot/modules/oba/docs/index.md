# oba

此模块可以查询 OpenBMCLAPI 的实时仪表盘、节点排行榜与赞助商信息，也可以按名称搜索节点。数据来自公开接口。

## 命令

### `oba status`

<CommandUsage usage="oba status" permission="public" />

此命令用于获取仪表盘数据，展示的内容包含：

- 当前在线节点数
- 5 分钟负载百分比
- 总带宽
- 当前出网带宽
- 当日请求数
- 当日全网总流量

消息另外附带 OpenBMCLAPI 版本与查询时间，无法获取版本号时省略版本信息。

<ChatExample
  :messages="[
    { role: 'user', text: '~oba status' },
    {
      role: 'bot',
      lines: [
        {
          key: 'oba.message.status.detail',
          params: {
            current_nodes: 21,
            load: '65.86%',
            bandwidth: 4091,
            current_bandwidth: '2694.27',
            hits: 80938008,
            size: '16.40 TB',
          },
        },
        { key: 'oba.message.status.version', params: { version: '1.15.0@3e45349' } },
        { key: 'oba.message.query_time', params: { query_time: '2026 年 11 月 12 日 22:50:00' } },
      ],
    },
  ]"
/>

### `oba node`

<CommandUsage usage="oba node [<rank>]" :params="['rank=节点排名，从 1 开始']" permission="public" />

此命令用于获取指定排名节点的状态，省略排名时默认查询第 1 名。

说明：

- 通过绿色与红色方块展示节点是否启用。
- 输出节点名称、ID、当日流量、当日请求数与查询时间。
- 节点包含赞助商信息时，机器人会单独发送赞助商名称、网站与横幅图片。横幅发送失败时仅发送文字部分。
- 排名小于 1 或超出排行榜范围时返回无效节点的提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~oba node' },
    {
      role: 'bot',
      lines: [
        {
          parts: [
            '🟩',
            {
              key: 'oba.message.node',
              params: {
                name: '大機機',
                id: '`6aaa9a7e835f5088b109e630`',
                size: '2.76 TB',
                hits: '13552970',
              },
            },
          ],
        },
        { key: 'oba.message.query_time', params: { query_time: '2026 年 11 月 12 日 22:50:00' } },
      ],
    },
  ]"
/>

### `oba top`

<CommandUsage usage="oba top [<rank>]" :params="['rank=起始排名，从 1 开始']" permission="public" />

此命令从指定排名开始列出至多 10 个节点。省略排名时从第 1 名开始，排名小于 1 时按第 1 名处理。每个节点展示名次、节点名称、ID、当日流量、当日请求数与赞助商名称，末尾附带折叠提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~oba top' },
    {
      role: 'bot',
      lines: [
        {
          parts: [
            '🟩 | ',
            {
              key: 'oba.message.top',
              params: {
                rank: 1,
                name: '大機機',
                id: '`6aaa9a7e835f5088b109e630`',
                size: '2.76 TB',
                hits: '13552970',
                sponsor_name: { key: 'message.unknown' },
              },
            },
          ],
        },
        {
          parts: [
            '🟩 | ',
            {
              key: 'oba.message.top',
              params: {
                rank: 2,
                name: '小雞雞2',
                id: '`6aafa697344966d359faac8a`',
                size: '2.64 TB',
                hits: '12966384',
                sponsor_name: { key: 'message.unknown' },
              },
            },
          ],
        },
        { key: 'message.collapse', params: { amount: 10 } },
      ],
    },
  ]"
/>

### `oba search`

<CommandUsage usage="oba search <keyword>" :params="['keyword=节点或赞助商名称关键词']" permission="public" />

此命令按节点名称或赞助商名称搜索，以不区分大小写的正则表达式匹配关键词。展示格式与 `oba top` 一致，名次沿用完整排行榜中的位置。

匹配结果超过 10 条时仅保留前 10 条并附带折叠提示，未找到匹配项时返回未找到节点的提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~oba search 小雞雞' },
    {
      role: 'bot',
      parts: [
        '🟩 | ',
        {
          key: 'oba.message.top',
          params: {
            rank: 2,
            name: '小雞雞2',
            id: '`6aafa697344966d359faac8a`',
            size: '2.64 TB',
            hits: '12966384',
            sponsor_name: { key: 'message.unknown' },
          },
        },
      ],
    },
  ]"
/>

### `oba sponsor`

<CommandUsage usage="oba sponsor" permission="public" />

此命令用于获取随机节点赞助商，发送赞助商名称、网站与横幅图片。横幅发送失败时仅发送文字内容。消息附带该赞助商与 Teahouse Studios 无从属关系的说明。

<ChatExample
  :messages="[
    { role: 'user', text: '~oba sponsor' },
    {
      role: 'bot',
      key: 'oba.message.sponsor',
      params: {
        name: '才……才不是笨蛋大笨蛋！',
        url: '`https://up.sc.cn/link/S8PNWufk`',
      },
    },
  ]"
/>
