---
title: 安装与开发
---

# mcv-rss：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-mcv_rss
```

安装包内含 2 个推送模块：

<PackageCatalog package="akari-bot-module-mcv_rss" />

`mcv-rss` 推送 Java 版正式版与快照，`mcbv-rss` 推送基岩版商店版本。管理员在会话中执行 <CommandInline command="module enable mcv-rss" /> 或 <CommandInline command="module enable mcbv-rss" /> 即可订阅，仅已启用的会话接收消息。

## 配置项

<ModuleConfig />

## 权限与平台能力

2 个模块均声明 `rss=True`，适用于全部已接入平台，运行时需满足以下条件：

- `mcv-rss` 依赖 WebRender 抓取更新日志页面，需在 core 配置中启用 `webrender.enable`。
- 推送更新日志链接时，目标会话需同时启用 `minecraft-news`。
- 出口 IP 所属国家（`Secret.ip_country`）为 `China` 或为空时，`mcbv-rss` 跳过当轮检查。

## 首轮轮询

机器人启动后的首轮轮询均不发送推送消息：

- `mcv-rss`：先记录当前版本与更新日志标题，后续发现未记录的新版本时再推送。
- `mcbv-rss`：跳过首轮记录与推送，下一轮仍检测到未记录的版本时再记录并推送。

## 数据表

<ModuleData />

版本记录保存在 core 的 `stored_data` 数据表中：

- `<客户端名称>|mcv_rss`：Java 版正式版与快照。
- `<客户端名称>|mcbv_rss`：基岩版正式版。
- `<客户端名称>|mcnews`：已处理的更新日志标题，与 `minecraft-news` 共用。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mcv_rss" />

外部数据源与轮询周期：

- **`piston-meta.mojang.com`**：Java 版版本清单，`mcv-rss` 每 60 秒轮询 1 次。
- **`www.minecraft.net`**：更新日志页面，`mcv-rss` 发现新版本时通过 WebRender 抓取。
- **Google Play**：基岩版应用信息，`mcbv-rss` 每 180 秒获取 1 次 `com.mojang.minecraftpe` 的版本号。
