---
title: 安装与开发
---

# minecraft-news：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

本文说明 `minecraft-news` 与 `feedback-news` 2 个模块的安装、配置、数据表与运行依赖。

## 安装

请执行以下命令安装该模块包：

```bash
akaribot module add akari-bot-module-minecraft_news
```

该包注册的模块如下：

<PackageCatalog package="akari-bot-module-minecraft_news" />

其中 `minecraft-news` 负责推送 Minecraft 官网新闻，`feedback-news` 负责推送 Minecraft Feedback 更新记录。

若需要启用对应模块，管理员可以在目标会话中执行 <CommandInline command="module enable minecraft-news" /> 或 <CommandInline command="module enable feedback-news" />。2 个模块互相声明对方为推荐模块，启用其中一个时，机器人会提示启用另一个。

## 配置项

<ModuleConfig />

## 权限与平台能力

2 个模块均声明了 `rss=True`，适用于全部已接入平台。场景管理员在目标会话中启用对应模块后，机器人会定时向该会话推送新文章。

`minecraft-news` 的运行要求与推送行为如下：

- 通过 WebRender 读取文章 JSON 与封面图片。运行前需要在 core 配置中启用 `webrender.enable`。
- 目标平台需要支持图片消息才能展示封面图片。获取封面图片失败时，机器人仅发送标题、摘要与链接。
- 首次检查时会将现有文章标题记录为初始状态，此后仅推送新发布的文章。

`feedback-news` 的请求与推送行为如下：

- 使用常规 HTTP 请求获取分区文章。每个分区每轮仅请求 1 次，失败后等待下一个轮询周期。
- 首次检查时会直接推送尚未记录的文章。

## 数据表

<ModuleData />

已记录的数据保存在 core 的 `stored_data` 数据表中。各键的用途如下：

- `<客户端名称>|mcnews`：保存 `minecraft-news` 已记录的文章标题，`mcv-rss` 的更新日志标题也写入该键。
- `<客户端名称>|mcfeedbacknews`：保存 `feedback-news` 已记录的文章名称。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-minecraft_news" />

2 个模块的定时任务均为每 600 秒执行一次。各模块读取的数据源如下：

- `www.minecraft.net`：提供新闻文章的 JSON 与封面图片。
- `minecraftfeedback.zendesk.com`：提供 `beta` 与 `article` 2 个帮助中心分区，模块每次从各分区读取 5 篇文章。
