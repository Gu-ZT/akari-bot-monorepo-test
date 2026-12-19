---
title: 安装与开发
---

# ip：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

安装命令：

```bash
akaribot module add akari-bot-module-ip
```

由管理员在会话中执行 <CommandInline command="module enable ip" /> 启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

<CommandInline command="ip" /> 公开可用，兼容所有已接入平台。

反向解析依赖运行环境的 DNS 配置。解析失败时仅记录警告日志，其余字段照常返回。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-ip" />

归属地数据取自 `https://api.ip.sb/geoip/{ip}`，反向解析调用 Python 标准库的 `socket.getnameinfo`。
