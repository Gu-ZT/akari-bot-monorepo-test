# mcv-rss

此模块用于定时检测 Minecraft：Java 版启动器与基岩版商店的版本更新，发现新版本时向已启用对应模块的会话推送消息。

## 推送

`mcv-rss` 与 `mcbv-rss` 均为定时推送模块，由定时任务自动触发。管理员可以在会话中执行 <CommandInline command="module enable mcv-rss" /> 或 <CommandInline command="module enable mcbv-rss" /> 启用对应模块。

2 个模块分别负责以下推送内容：

- `mcv-rss`：检测 Java 版正式版与快照，发现未记录的新版本时推送版本号、更新时间与推送时间。
- `mcbv-rss`：通过 Google Play 检测基岩版正式版，发现未记录的新版本时推送版本号。

`mcv-rss` 检测到新版本时还会检查 `minecraft.net` 上的更新日志标题。若该标题尚未记录，`mcv-rss` 会向已启用 `minecraft-news` 模块的会话推送对应的更新日志链接。

模块会记录已检测到的版本与更新日志标题，仅在发现未记录的新内容时触发推送。

机器人所在网络出口位于中国大陆或尚未识别所在地区时，`mcbv-rss` 会跳过基岩版更新推送。

## 推送示例

以下示例展示在会话中启用对应模块后收到的新版本推送效果。

### Java 版正式版

检测到新的 Java 版正式版时，`mcv-rss` 的推送内容如下：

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

检测到新的 Java 版快照时，`mcv-rss` 的推送内容如下：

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

检测到新的基岩版正式版时，`mcbv-rss` 的推送内容如下：

<ChatExample
  :messages="[
    { role: 'user', text: '~module enable mcbv-rss' },
    { role: 'bot', key: 'core.message.module.enable.success', params: { module: 'mcbv-rss' } },
    { role: 'divider', text: '' },
    { role: 'bot', key: 'mcv_rss.message.mcbv-rss', params: { version: '1.26.62.1' } },
  ]"
/>
