---
title: 安装与开发
---

# tweet：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请使用以下命令在实例中安装此模块：

```bash
akaribot module add akari-bot-module-tweet
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable tweet" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令与正则规则对所有用户公开，适用于全部已接入平台。

生成摘要图片需要实例启用 WebRender，且目标平台支持发送图片消息。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-tweet" />

此模块在运行时会调用以下外部服务：

- `react-tweet.vercel.app`：提供推文数据接口，用于获取推文正文与作者信息。
- `react-tweet-next.vercel.app`：提供推文渲染页面，供 WebRender 加载。
- WebRender：提供网页截图服务，用于截取渲染页面并生成摘要图片。
