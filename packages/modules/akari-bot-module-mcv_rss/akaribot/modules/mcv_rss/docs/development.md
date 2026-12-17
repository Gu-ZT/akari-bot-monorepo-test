---
title: 安装与开发
---

# mcv-rss：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-mcv_rss
```

<PackageCatalog package="akari-bot-module-mcv_rss" />

其中 `mcv-rss` 负责 Java 版正式版与快照推送，`mcbv-rss` 负责基岩版商店版本推送。若需要在会话中接收推送，管理员可以在会话中执行 `module enable mcv-rss` 或 `module enable mcbv-rss` 启用对应模块。仅启用了对应模块的会话才会收到推送消息。

## 配置项

<ModuleConfig />

## 权限与平台能力

2 个模块均声明了 `rss=True`，适用于全部已接入平台。场景管理员在会话中启用对应模块后，机器人会定时推送新版本消息。

`mcv-rss` 通过 WebRender 获取更新日志页面，实例需要在 core 配置中启用 `webrender.enable`。推送更新日志还要求目标会话同时启用 `minecraft-news` 模块。出口 IP 所属国家为 `China` 或尚未探测到国家时，`mcbv-rss` 在当前轮询中跳过推送。

## 首轮轮询

启用后的首轮轮询不会补发已经发布的版本。

`mcv-rss` 首轮仅记录当前版本并缓存更新日志标题。

`mcbv-rss` 首轮会跳过版本记录与消息推送，待下一轮仍检测到未记录的版本时再发送。

## 数据表

<ModuleData />

版本记录写入 core 的 `stored_data` 数据表：

- `<客户端名称>|mcv_rss`：保存 Java 版正式版与快照。
- `<客户端名称>|mcbv_rss`：保存基岩版正式版。
- `<客户端名称>|mcnews`：保存已处理的更新日志标题，与 `minecraft_news` 共用。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mcv_rss" />

外部服务与轮询周期：

- **`piston-meta.mojang.com`**：提供 Java 版版本清单，`mcv-rss` 每 60 秒读取一次。
- **`www.minecraft.net`**：更新日志页面通过 WebRender 获取。
- **Google Play**：获取 `com.mojang.minecraftpe` 版本号，`mcbv-rss` 每 180 秒读取一次。
