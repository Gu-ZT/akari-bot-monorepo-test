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
  :log="[
    '用户：~module enable mcv-rss',
    '机器人：成功：开启模块“mcv-rss”。',
    '〰〰〰',
    '机器人：启动器已更新 26.3 正式版。',
    '更新时间： 2026-09-15 19:23:02 (UTC+8)',
    '推送时间：2026-09-15 19:24:02 (UTC+8)',
  ]"
/>

### Java 版快照

<ChatExample
  :log="[
    '用户：~module enable mcv-rss',
    '机器人：成功：开启模块“mcv-rss”。',
    '〰〰〰',
    '机器人：启动器已更新 26.4-snapshot-8 快照。',
    '更新时间： 2026-11-10 22:20:05 (UTC+8)',
    '推送时间：2026-11-10 22:21:05 (UTC+8)',
  ]"
/>

### 基岩版

<ChatExample
  :log="[
    '用户：~module enable mcbv-rss',
    '机器人：成功：开启模块“mcbv-rss”。',
    '〰〰〰',
    '机器人：Google Play 商店已更新基岩版 1.26.62.1 正式版。',
  ]"
/>

`mcbv-rss` 通过 Google Play 查询版本。机器人所在网络出口位于中国大陆或尚未识别出所在地区时，不会执行基岩版版本推送。
