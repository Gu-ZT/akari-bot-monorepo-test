---
title: 安装与开发
---

# arcaea-rss：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

使用以下命令安装此模块：

```bash
akaribot module add akari-bot-module-arcaea_rss
```

安装后，管理员在需要接收推送的会话中执行 <CommandInline command="module enable arcaea-rss" /> 启用此模块。机器人仅向已启用此模块的会话推送消息。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块通过 `Bot.post_message` 向已启用该模块的会话主动推送消息。

此模块每 60 秒轮询一次 `https://webapi.lowiro.com/webapi/serve/static/bin/arcaea/apk/`。接口请求仅尝试一次，获取或解析失败时定时任务会等待下一个周期。若任务执行期间抛出异常，机器人会在调试模式下记录异常调用栈。

机器人启动后的首次成功检查仅记录当前版本。后续检查发现新版本时，此模块会推送版本号与下载地址，同一版本仅推送一次。

## 数据表

<ModuleData />

已记录的版本号按客户端分别保存在 core 的 `stored_data` 数据表中，键名格式为 `<客户端名称>|arcaea_rss`。同一实例下的多个客户端各自维护独立记录。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-arcaea_rss" />

外部服务为 `webapi.lowiro.com` 提供的安装包信息接口。
