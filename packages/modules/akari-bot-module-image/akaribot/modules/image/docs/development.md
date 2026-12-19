---
title: 安装与开发
---

# image：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

安装命令：

```bash
akaribot module add akari-bot-module-image
```

由管理员在会话中执行 <CommandInline command="module enable image" /> 启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

- 声明了 `required_superuser=True`，仅超级用户可调用。
- 平台需要支持接收与发送图片消息。
- 会从当前消息或后续等待的消息中提取图片，填充白色背景后回传。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-image" />

图片处理完全在本地执行，不依赖外部网络。
