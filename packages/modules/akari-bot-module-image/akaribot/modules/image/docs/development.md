---
title: 安装与开发
---

# image：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-image
```

安装后，管理员需要在会话中执行 `module enable image` 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块声明了 `required_superuser=True`，仅超级用户可执行模块内的命令。运行平台需要支持接收与发送图片消息。此模块从当前消息或后续消息中提取图片元素，填充白色背景后发送转换生成的图片。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-image" />

此模块不使用外部网络服务。
