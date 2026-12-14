---
title: 安装与开发
---

# whois：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-whois
```

安装后，管理员需要在会话中执行 `module enable whois` 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对普通用户开放，不要求管理员或超级用户权限。模块未声明平台限制，所有已接入的平台均可以使用。查询结果为文本，字段数量取决于注册局实际返回的数据。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-whois" />

外部服务为各级 WHOIS 服务器，模块通过 `python-whois` 按域名后缀建立连接。响应中的日期字段为列表时选取第一项，按 UTC 解析后转换为会话时区。
