---
title: 安装与开发
---

# nbnhhsh：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请运行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-nbnhhsh
```

安装完成后，管理员需要在会话中执行 <CommandInline command="module enable nbnhhsh" /> 启用此模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对所有用户公开，适用于全部已接入平台。模块声明的支持语言仅包含简体中文（`zh_cn`）。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-nbnhhsh" />

查询时，此模块向外部服务 `https://lab.magiconch.com/api/nbnhhsh/guess` 发送 HTTP POST 请求，并以 JSON 格式提交待查询文本。
