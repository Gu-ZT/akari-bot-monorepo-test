---
title: 安装与开发
---

# 3dsdb：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-threedsdb
```

管理员在会话中执行 <CommandInline command="module enable 3dsdb" /> 后启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

命令对所有用户开放，适用于全部已接入平台，以纯文本返回结果。

## 数据表

<ModuleData />

只读应用清单随包分发在 `assets/data/` 目录，包括 `list_JP.json`、`list_TW.json`、`list_KR.json`、`list_US.json` 与 `list_GB.json`。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-threedsdb" />

所有搜索均基于包内静态 JSON 文件在本机完成，无需访问外部网络服务。
