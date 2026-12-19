---
order: 61
---

# analytics

统计命令的调用次数与分布，全模块需要超级用户权限。

## 统计查询

### `analytics`

<CommandUsage usage="analytics" permission="superuser" :aliases="['ana']" />

输出总调用次数、今日调用次数与首条记录的时间。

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

绘制近 30 天的命令调用次数折线图，支持按模块筛选。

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

绘制近 12 个月的命令调用次数折线图，支持按模块筛选。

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

以横向条形图展示各模块的调用排行榜，`<rank>` 默认为 30。

<ChatExample
  :messages="[
    { role: 'user', text: '~analytics modules 5' },
    { role: 'bot', text: '（横向条形图：模块命令调用量前 5 名）' },
  ]"
/>

## 运行条件与数据来源

- 统计功能停用时，所有子命令均提示已停用。
- 缺少 `matplotlib` 时跳过图表生成，仅提示安装 `image` 可选依赖组（extra）。
- 统计数据由 `telemetry` 写入，参见 [telemetry](telemetry.md)。
