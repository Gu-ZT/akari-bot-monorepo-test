# oba

查询 OpenBMCLAPI 公开接口的实时仪表盘、节点排行榜、节点搜索结果及赞助商信息。

## 命令

### `oba status`

<CommandUsage usage="oba status" permission="public" />

拉取仪表盘汇总数据，包含当前在线节点数、5 分钟负载百分比、总带宽、当前出网带宽、当日请求数与当日全网总流量，并附带 OpenBMCLAPI 最新版本（获取失败时省略）与查询时间。

示例：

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

查看指定排名节点的详情，省略 `<rank>` 时默认第 1 名。排名小于 1 或超出排行榜范围时提示节点无效。

- 状态方块：绿色表示已启用，红色表示未启用。
- 返回字段：节点名称、ID、当日流量、当日请求数与查询时间。
- 若节点存在赞助商，额外发送一条赞助商名称、网站与横幅图片（横幅发送失败时保留文字）。

示例：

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

从指定名次起列出最多 10 个节点，末尾附带折叠提示。省略排名或传入小于 1 的值时均从第 1 名开始。每行展示启用状态、名次、名称、ID、当日流量、当日请求数与赞助商名称。

示例：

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

按不区分大小写的正则表达式匹配节点名称或赞助商名称，输出格式与 <CommandInline command="oba top" /> 相同并保留原排行榜名次。超过 10 条时截断并附带折叠提示，无匹配项时提示未找到结果。

示例：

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

随机抽取一位节点赞助商，发送其名称、网站与横幅图片（横幅发送失败时仅发送文字），并附带该赞助商与 Teahouse Studios 无从属关系的说明。

示例：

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
