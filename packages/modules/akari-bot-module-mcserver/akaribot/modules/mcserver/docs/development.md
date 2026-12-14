---
title: 安装与开发
---

# mcserver：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-mcserver
```

安装完成后，管理员可以在会话中执行 `module enable mcserver` 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令未声明管理员或超级用户限制，普通用户可以直接执行。模块未声明平台限制，`available_for` 使用默认值 `*`。

模块查询时会直接连接目标服务器，运行环境的网络需要允许访问对应端口。Java 版查询会解析 SRV 记录，超时后改用 `motd.wd-api.com` 的 HTTP 接口。基岩版查询在超时后同样改用 `motd.wd-api.com` 提供的接口。

两个版本的结果在发送前都会经过 core 的内容安全检查。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mcserver" />

外部服务包括目标 Minecraft 服务器（Java 版协议与基岩版 RakNet 协议）及超时回退接口 `motd.wd-api.com`。
