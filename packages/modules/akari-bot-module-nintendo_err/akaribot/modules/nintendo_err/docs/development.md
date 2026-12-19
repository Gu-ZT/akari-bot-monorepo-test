---
title: 安装与开发
---

# nintendo-err：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请执行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-nintendo_err
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable nintendo-err" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对所有用户公开，适用于全部已接入平台。结果以嵌入卡片返回，提示文案与已本地化的字段名称随会话语言展示。各错误代码的具体说明来自包内收录数据。

## 数据表

<ModuleData />

错误代码数据随模块安装包分发。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-nintendo_err" />

错误代码数据内置于包内的 `ctr_support.py`、`ctr_results.py`、`wiiu_support.py`、`wiiu_results.py` 与 `switch.py` 中。所有查询过程均在本机完成。
