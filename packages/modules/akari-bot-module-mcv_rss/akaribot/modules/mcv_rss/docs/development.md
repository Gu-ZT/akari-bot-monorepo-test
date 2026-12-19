---
title: 安装与开发
---

# mcv-rss：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

执行以下命令安装该模块包：

```bash
akaribot module add akari-bot-module-mcv_rss
```

该包包含以下模块：

<PackageCatalog package="akari-bot-module-mcv_rss" />

其中 `mcv-rss` 负责 Java 版正式版与快照推送，`mcbv-rss` 负责基岩版商店版本推送。

若需要在会话中接收推送，管理员可以执行 <CommandInline command="module enable mcv-rss" /> 或 <CommandInline command="module enable mcbv-rss" /> 启用对应模块。仅已启用对应模块的会话会收到推送消息。

## 配置项

<ModuleConfig />

## 权限与平台能力

2 个模块均声明了 `rss=True`，适用于全部已接入平台。管理员在会话中启用对应模块后，机器人会定时推送新版本消息。

模块运行条件如下：

- `mcv-rss` 通过 WebRender 获取更新日志页面，实例需要在 core 配置中启用 `webrender.enable`。
- 推送更新日志链接时，目标会话需要同时启用 `minecraft-news` 模块。
- 出口 IP 所属国家（`Secret.ip_country`）为 `China` 或为空时，`mcbv-rss` 会跳过当前轮询。

## 首轮轮询

机器人启动后，2 个模块在首轮轮询中均跳过消息推送，具体处理方式如下：

- `mcv-rss`：首轮仅记录当前版本与对应更新日志标题，后续轮询检测到未记录的新版本时再发送推送。
- `mcbv-rss`：首轮跳过版本记录与消息推送，待下一轮仍检测到未记录的版本时再记录并发送推送。

## 数据表

<ModuleData />

版本记录写入 core 的 `stored_data` 数据表，对应键名如下：

- `<客户端名称>|mcv_rss`：保存 Java 版正式版与快照。
- `<客户端名称>|mcbv_rss`：保存基岩版正式版。
- `<客户端名称>|mcnews`：保存已处理的更新日志标题，与 `minecraft-news` 模块共用。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mcv_rss" />

模块访问的外部服务与轮询周期如下：

- **`piston-meta.mojang.com`**：提供 Java 版版本清单，`mcv-rss` 每 60 秒读取一次。
- **`www.minecraft.net`**：提供更新日志页面，`mcv-rss` 检测到新版本时通过 WebRender 获取页面内容。
- **Google Play**：提供基岩版应用信息，`mcbv-rss` 每 180 秒获取一次 `com.mojang.minecraftpe` 的版本号。
