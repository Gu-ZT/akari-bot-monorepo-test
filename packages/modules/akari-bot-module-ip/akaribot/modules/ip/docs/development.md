---
title: 安装与开发
---

# ip：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请运行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-ip
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable ip" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

<CommandInline command="ip" /> 命令对所有用户开放。此模块支持全部已接入平台。

反向解析依赖运行环境的 DNS。解析失败时，此模块仅记录警告日志，其余字段正常输出。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-ip" />

归属地查询使用 `https://api.ip.sb/geoip/{ip}` 接口。反向解析调用 Python 标准库的 `socket.getnameinfo` 函数。
