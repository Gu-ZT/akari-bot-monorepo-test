---
title: 安装与开发
---

# arcaea-rss：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

运行以下命令安装包：

```bash
akaribot module add akari-bot-module-arcaea_rss
```

管理员需在接收推送的会话中执行 <CommandInline command="module enable arcaea-rss" />。机器人仅向已启用该模块的会话发送通知。

## 配置项

<ModuleConfig />

## 权限与平台能力

推送消息通过 `Bot.post_message` 主动发出。

后台任务每 60 秒轮询一次 `https://webapi.lowiro.com/webapi/serve/static/bin/arcaea/apk/`，单次检查仅请求 1 次。获取或解析失败时直接等待下个周期。任务抛出异常时，调试模式下会记录调用栈。

启动后首次成功检查仅写入当前版本作为基准。此后检测到新版本时推送版本号与下载地址，同一版本仅推送 1 次。

## 数据表

<ModuleData />

已记录的版本号按客户端写入 core 的 `stored_data` 数据表，键名格式为 `<客户端名称>|arcaea_rss`，同一实例下的不同客户端互不干扰。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-arcaea_rss" />

外部数据来源为 `webapi.lowiro.com` 的安装包信息接口。
