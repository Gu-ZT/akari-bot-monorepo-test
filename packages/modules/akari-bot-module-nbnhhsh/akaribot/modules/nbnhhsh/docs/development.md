---
title: 安装与开发
---

# nbnhhsh：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-nbnhhsh
```

安装完成后，管理员在会话中执行 <CommandInline command="module enable nbnhhsh" /> 启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

命令对所有用户开放，适用于全部已接入平台，支持语言仅限简体中文（`zh_cn`）。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-nbnhhsh" />

查询时向 `https://lab.magiconch.com/api/nbnhhsh/guess` 发送 HTTP POST 请求，请求体以 JSON 格式提交待查文本。
