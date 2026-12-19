# mcv-rss

定时监测 Minecraft：Java 版启动器与基岩版商店的版本更新，发现新版本时向已启用的会话自动推送。

## 推送

`mcv-rss` 与 `mcbv-rss` 均为定时推送模块，管理员可按需在会话中执行 <CommandInline command="module enable mcv-rss" /> 或 <CommandInline command="module enable mcbv-rss" /> 启用：

- `mcv-rss`：检查 Java 版正式版与快照，发现未记录的新版本时推送版本号、更新时间与推送时间。检测到新版本时还会检查 `minecraft.net` 上的更新日志标题，标题未记录则同步推送链接至已启用 `minecraft-news` 的会话。
- `mcbv-rss`：检查 Google Play 上的基岩版正式版，有新版本时推送版本号。出口网络位于中国大陆或尚未识别所在地区时跳过检查。

2 个模块都会记录已推送过的版本与更新日志标题，避免重复通知。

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
