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
  :log="[
    '用户：~analytics',
    '机器人：机器人已执行命令次数（自 2026-11-01 00:00:00 (UTC+8) 开始统计）：12486',
    '今日已执行命令次数：98',
  ]"
/>

### `analytics days`

<CommandUsage usage="analytics days [<module>]" :params="['module=按模块名筛选，省略则不筛选']" permission="superuser" :aliases="['ana days']" />

此命令输出近 30 天的命令调用次数折线图，可按模块筛选。

<ChatExample
  :log="[
    '用户：~analytics days',
    '机器人：最近 30 天的所有命令调用次数统计（自 2026-11-01 00:00:00 (UTC+8) 开始统计）：',
  ]"
/>

### `analytics year`

<CommandUsage usage="analytics year [<module>]" :params="['module=按模块名筛选，省略则不筛选']" permission="superuser" :aliases="['ana year']" />

此命令输出近 12 个月的命令调用次数折线图，可按模块筛选。

<ChatExample
  :log="[
    '用户：~analytics year petal',
    '机器人：最近一年的“petal”命令调用次数统计（自 2026-11-01 00:00:00 (UTC+8) 开始统计）：',
  ]"
/>

### `analytics modules`

<CommandUsage usage="analytics modules [<rank>]" :params="['rank=列出的模块数，默认为 30']" permission="superuser" :aliases="['ana modules']" />

此命令以横向条形图展示各模块的命令调用排行榜，`<rank>` 默认为 30。

<ChatExample
  :log="[
    '用户：~analytics modules 5',
    '机器人：（横向条形图：模块命令调用次数排行，取前 5 个模块）',
  ]"
/>

统计功能停用时，机器人提示该功能已停用。缺少 `matplotlib` 时，机器人提示安装 `image` 可选依赖组（extra），不生成图表。

统计数据通过 `telemetry` 写入，参见 [telemetry](telemetry.md)。
