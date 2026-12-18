---
title: 安装与开发
---

# nintendo-err：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-nintendo_err
```

安装后，管理员需要在会话中执行 `module enable nintendo-err` 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对所有用户开放，适用于全部已接入平台。结果以嵌入卡片返回，字段名称与提示文案随会话语言本地化，各错误代码的具体说明取自包内收录数据。

## 数据表

<ModuleData />

错误代码数据随模块安装包分发。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-nintendo_err" />

错误代码数据随模块安装包提供，位于包内的 `ctr_support.py`、`ctr_results.py`、`wiiu_support.py`、`wiiu_results.py` 与 `switch.py`，查询过程全部在本机完成。
