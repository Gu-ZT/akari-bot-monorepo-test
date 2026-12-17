---
order: 61
---

# analytics

此模块用于统计命令的调用次数与分布。模块级权限为超级用户。

## 统计查询

### `analytics`

<CommandUsage usage="analytics" permission="superuser" :aliases="['ana']" />

此命令输出命令总调用次数、今日调用次数与首条记录的时间。

<ChatExample
  :messages="[
    { role: 'user', text: '~analytics' },
    {
      role: 'bot',
      key: 'core.message.analytics.counts',
      params: { first_record: '2026-11-01 00:00:00 (UTC+8)', counts: 12486, counts_today: 98 },
    },
  ]"
/>

### `analytics days`

<CommandUsage usage="analytics days [<module>]" :params="['module=按模块名筛选，省略则不筛选']" permission="superuser" :aliases="['ana days']" />

此命令输出近 30 天的命令调用次数折线图，可按模块筛选。

<ChatExample
  :messages="[
    { role: 'user', text: '~analytics days' },
    {
      role: 'bot',
      key: 'core.message.analytics.days.total',
      params: { first_record: '2026-11-01 00:00:00 (UTC+8)' },
    },
  ]"
/>

### `analytics year`

<CommandUsage usage="analytics year [<module>]" :params="['module=按模块名筛选，省略则不筛选']" permission="superuser" :aliases="['ana year']" />

此命令输出近 12 个月的命令调用次数折线图，可按模块筛选。

<ChatExample
  :messages="[
    { role: 'user', text: '~analytics year petal' },
    {
      role: 'bot',
      key: 'core.message.analytics.year',
      params: { module: 'petal', first_record: '2026-11-01 00:00:00 (UTC+8)' },
    },
  ]"
/>

### `analytics modules`

<CommandUsage usage="analytics modules [<rank>]" :params="['rank=列出的模块数，默认为 30']" permission="superuser" :aliases="['ana modules']" />

此命令以横向条形图展示各模块的命令调用排行榜，`<rank>` 默认为 30。

<ChatExample
  :messages="[
    { role: 'user', text: '~analytics modules 5' },
    { role: 'bot', text: '（横向条形图：模块命令调用量前 5 名）' },
  ]"
/>

统计功能停用时，机器人提示该功能已停用。缺少 `matplotlib` 时，机器人仅提示安装 `image` 可选依赖组（extra）并跳过图表生成。

统计数据通过 `telemetry` 写入，参见 [telemetry](telemetry.md)。
