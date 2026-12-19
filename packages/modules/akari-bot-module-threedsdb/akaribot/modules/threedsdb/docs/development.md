---
title: 安装与开发
---

# 3dsdb：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请执行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-threedsdb
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable 3dsdb" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对所有用户公开，适用于全部已接入平台，结果以文本消息返回。

## 数据表

<ModuleData />

应用清单以只读 JSON 文件形式随模块安装包分发，存放在 `assets/data/` 目录中，包含 `list_JP.json`、`list_TW.json`、`list_KR.json`、`list_US.json` 与 `list_GB.json`。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-threedsdb" />

此模块的所有搜索均基于包内静态清单文件在本机完成，无需访问外部网络服务。
