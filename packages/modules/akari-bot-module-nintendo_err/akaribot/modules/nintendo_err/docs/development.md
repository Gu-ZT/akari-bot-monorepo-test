---
title: 安装与开发
---

# nintendo-err：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-nintendo_err
```

管理员在会话中执行 <CommandInline command="module enable nintendo-err" /> 后启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

命令对所有用户开放，适用于全部已接入平台。结果以嵌入卡片返回，提示文案与已本地化的字段名称随会话语言展示。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-nintendo_err" />

错误代码表随包内置在 `ctr_support.py`、`ctr_results.py`、`wiiu_support.py`、`wiiu_results.py` 与 `switch.py` 中，全部查询均在本机离线完成。
