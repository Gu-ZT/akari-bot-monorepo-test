---
title: 安装与开发
---

# tweet：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-tweet
```

管理员在会话中执行 <CommandInline command="module enable tweet" /> 后启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

命令与正则规则对所有用户开放，适用于全部已接入平台。生成摘要图片依赖实例启用 WebRender，且目标平台需支持发送图片消息。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-tweet" />

运行时依赖以下外部服务：

- `react-tweet.vercel.app`：提供推文正文与作者信息的数据接口。
- `react-tweet-next.vercel.app`：提供供 WebRender 加载的推文渲染页面。
- WebRender：截取渲染页面并生成摘要图片。
