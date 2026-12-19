---
title: 安装与开发
---

# whois：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请执行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-whois
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable whois" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对所有用户公开，适用于全部已接入平台。查询结果为文本，字段数量取决于注册局实际返回的数据。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-whois" />

外部服务为各级 WHOIS 服务器，此模块通过 `python-whois` 按域名后缀建立连接。响应中的日期字段均按 UTC 解析后转换为会话时区。若日期字段为列表，此模块会选取第一项。
