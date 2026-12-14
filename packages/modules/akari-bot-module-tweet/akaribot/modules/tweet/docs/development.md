---
title: 安装与开发
---

# tweet：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-tweet
```

安装后，管理员需要在会话中执行 `module enable tweet` 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令与正则匹配对普通用户开放，不要求管理员或超级用户权限。模块未声明平台限制，所有已接入的平台均可以使用。

生成摘要图片需要实例启用 WebRender，且目标平台需要支持发送图片消息。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-tweet" />

外部服务为 `react-tweet.vercel.app` 数据接口、`react-tweet-next.vercel.app` 渲染页面与 WebRender 截图服务。
