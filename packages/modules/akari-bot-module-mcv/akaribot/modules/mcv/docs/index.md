# mcv

此模块可以查询 Minecraft：Java 版启动器最新正式版与快照，以及基岩版在 Google Play 商店与 Microsoft Store 的最新正式版。

## 命令

### `mcv`

<CommandUsage usage="mcv" permission="public" />

此命令用于查询 Java 版最新正式版与最新快照，以及两者的发布时间。获取失败时，结果中会展示失败提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~mcv' },
    {
      role: 'bot',
      key: 'mcv.message.mcv',
      params: {
        launcher_ver: {
          key: 'mcv.message.mcv.launcher',
          params: {
            release: '`1.21.4`',
            release_time: '2025 年 01 月 02 日 02:00:00 (UTC+8)',
            snapshot: '`25w02a`',
            snapshot_time: '2025 年 01 月 08 日 23:00:00 (UTC+8)',
          },
        },
      },
    },
  ]"
/>

### `mcv mcbv`

<CommandUsage usage="mcv mcbv" permission="public" :aliases="['mcbv']" />

此命令用于查询基岩版在 Google Play 与 Microsoft Store 的最新正式版。若某一数据源请求失败，该数据源对应的条目展示为获取失败，另一数据源的结果不受影响。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~mcv mcbv' },
    {
      role: 'bot',
      lines: [
        { key: 'mcv.message.mcbv.play_store' },
        '`1.21.51`',
        { key: 'mcv.message.mcbv.ms_store' },
        '`1.21.51`',
      ],
    },
  ]"
/>
