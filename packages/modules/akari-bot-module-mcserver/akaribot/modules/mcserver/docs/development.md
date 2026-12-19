---
title: 安装与开发
---

# mcserver：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请执行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-mcserver
```

安装完成后，管理员可以在会话中执行 <CommandInline command="module enable mcserver" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对所有用户开放，适用于全部已接入平台（`available_for` 使用默认值 `*`）。

运行说明：

- 此模块在查询时会直接连接目标服务器，运行环境的网络需要允许访问对应端口。
- Java 版查询会解析域名的服务记录（SRV）。
- Java 版与基岩版查询超时后，均会自动改用 `motd.wd-api.com` 的 HTTP 接口。
- 2 个版本的查询结果在发送前均会经过 core 的内容安全检查。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mcserver" />

外部服务包括目标 Minecraft 服务器（Java 版协议与基岩版 RakNet 协议）及超时回退接口 `motd.wd-api.com`。
