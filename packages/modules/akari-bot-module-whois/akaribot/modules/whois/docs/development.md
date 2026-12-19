---
title: 安装与开发
---

# whois：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-whois
```

管理员在会话中执行 <CommandInline command="module enable whois" /> 后启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

命令对所有用户开放，适用于全部已接入平台，返回纯文本结果，具体字段取决于注册局返回的数据。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-whois" />

模块通过 `python-whois` 按域名后缀直连各级 WHOIS 服务器。响应日期按 UTC 解析后转换为会话时区，字段为列表时取第 1 项。
