# mcv

获取 Minecraft：Java 版启动器最新正式版与快照，以及基岩版在 Google Play 商店与 Microsoft Store 中的最新正式版。

## 命令

### `mcv`

<CommandUsage usage="mcv" permission="public" />

查询 Java 版最新正式版、最新快照及各自发布时间。获取版本清单失败时返回失败提示。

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

查询基岩版在 Google Play 商店与 Microsoft Store 中的最新正式版。其中一个数据源请求失败时，对应条目展示为“获取失败”，另一数据源仍正常返回。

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
