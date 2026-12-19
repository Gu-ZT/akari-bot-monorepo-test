---
title: 安装与开发
---

# coin：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

运行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-coin
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable coin" /> 启用模块。

## 配置项

<ModuleConfig table="module_coin" />

配置字段说明：

<ModuleConfigFields table="module_coin" />

`coin_limit` 必须大于 0，3 项结果权重均不得小于 0。配置值超出范围时，命令会返回配置错误提示。

## 权限与平台能力

此模块适用于所有平台，命令对所有用户开放。随机数由 `akari-bot-core` 的 `Random` 生成，此模块按权重区间计算抛掷结果。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-coin" />

此模块无需外部网络服务。
