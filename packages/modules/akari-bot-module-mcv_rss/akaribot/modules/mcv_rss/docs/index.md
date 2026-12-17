# mcv-rss

此模块用于定时检测 Minecraft：Java 版启动器与基岩版商店版本，发现新版本时向启用了对应模块的会话推送消息。

## 推送

`mcv-rss` 与 `mcbv-rss` 均不提供聊天命令，消息通过定时任务触发：

- `mcv-rss` 检测 Java 版正式版与快照，发现新版本时推送版本号、更新时间与推送时间。
- `mcbv-rss` 检测基岩版正式版，发现新版本时推送版本号信息。

`mcv-rss` 检测到新版本时还会检查更新日志标题。标题未记录时，`mcv-rss` 会向启用了 `minecraft-news` 的会话推送 `minecraft.net` 的更新日志链接。

## 推送示例

### Java 版正式版

<ChatExample
  :messages="[
    { role: 'user', text: '~module enable mcv-rss' },
    { role: 'bot', key: 'core.message.module.enable.success', params: { module: 'mcv-rss' } },
    { role: 'divider', text: '' },
    {
      role: 'bot',
      key: 'mcv_rss.message.mcv-rss.release',
      params: {
        version: '26.3',
        record_time: '2026-09-15 19:23:02 (UTC+8)',
        posted_time: '2026-09-15 19:24:02 (UTC+8)',
      },
    },
  ]"
/>

### Java 版快照

<ChatExample
  :messages="[
    { role: 'user', text: '~module enable mcv-rss' },
    { role: 'bot', key: 'core.message.module.enable.success', params: { module: 'mcv-rss' } },
    { role: 'divider', text: '' },
    {
      role: 'bot',
      key: 'mcv_rss.message.mcv-rss.snapshot',
      params: {
        version: '26.4-snapshot-8',
        record_time: '2026-11-10 22:20:05 (UTC+8)',
        posted_time: '2026-11-10 22:21:05 (UTC+8)',
      },
    },
  ]"
/>

### 基岩版

<ChatExample
  :messages="[
    { role: 'user', text: '~module enable mcbv-rss' },
    { role: 'bot', key: 'core.message.module.enable.success', params: { module: 'mcbv-rss' } },
    { role: 'divider', text: '' },
    { role: 'bot', key: 'mcv_rss.message.mcbv-rss', params: { version: '1.26.62.1' } },
  ]"
/>

`mcbv-rss` 通过 Google Play 查询版本。机器人所在网络出口位于中国大陆或尚未识别出所在地区时，模块会跳过基岩版更新推送。
