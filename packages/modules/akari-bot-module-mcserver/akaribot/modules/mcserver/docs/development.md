---
title: 安装与开发
---

# mcserver：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

通过 CLI 添加模块：

```bash
akaribot module add akari-bot-module-mcserver
```

管理员在会话中执行 <CommandInline command="module enable mcserver" /> 后生效。

## 配置项

<ModuleConfig />

## 权限与平台能力

命令对所有用户开放，适用于全部已接入平台（`available_for` 使用默认值 `*`）。

- 查询会直连目标服务器，运行环境的网络需放行对应端口。
- Java 版查询会解析域名的服务记录（SRV）。
- Java 版与基岩版探测超时后均会自动改用 `motd.wd-api.com` 的 HTTP 接口。
- 2 个版本的返回内容在发送前均会通过 core 的内容安全检查。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mcserver" />

除直连目标 Minecraft 服务器（Java 版协议与基岩版 RakNet 协议）外，超时回退会调用 `motd.wd-api.com`。
