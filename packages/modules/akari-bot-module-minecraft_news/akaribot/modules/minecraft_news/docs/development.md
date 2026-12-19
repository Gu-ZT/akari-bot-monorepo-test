---
title: 安装与开发
---

# minecraft-news：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-minecraft_news
```

本包注册 2 个推送模块：

<PackageCatalog package="akari-bot-module-minecraft_news" />

管理员可在目标会话中执行 <CommandInline command="module enable minecraft-news" /> 或 <CommandInline command="module enable feedback-news" /> 启用。两者互为推荐模块，启用其一时机器人会提示一并启用另一个。

## 配置项

<ModuleConfig />

## 权限与平台能力

2 个模块均声明 `rss=True`，适用于全部已接入平台，由场景管理员按会话开启订阅。

- `minecraft-news`：通过 WebRender 读取文章 JSON 与封面图片，实例需启用 `webrender.enable`。平台支持图片消息时展示封面，拉取失败时仅发送标题、摘要与链接。首轮检查将现有文章标题记为初始状态，此后仅推送新增文章。
- `feedback-news`：通过常规 HTTP 请求获取分区文章，每个分区每轮仅请求 1 次，失败后等待下一周期。首轮检查直接推送未记录的文章。

## 数据表

<ModuleData />

记录保存在 core 的 `stored_data` 数据表中：

- `<客户端名称>|mcnews`：`minecraft-news` 已记录的文章标题，`mcv-rss` 的更新日志标题也写入该键。
- `<客户端名称>|mcfeedbacknews`：`feedback-news` 已记录的文章名称。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-minecraft_news" />

2 个定时任务均每 600 秒执行 1 次：

- `www.minecraft.net`：新闻文章 JSON 与封面图片。
- `minecraftfeedback.zendesk.com`：`beta` 与 `article` 2 个帮助中心分区，每分区每次读取 5 篇文章。
