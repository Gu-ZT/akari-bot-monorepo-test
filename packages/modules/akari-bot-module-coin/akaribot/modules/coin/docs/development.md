---
title: 安装与开发
---

# coin：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

安装命令：

```bash
akaribot module add akari-bot-module-coin
```

由管理员在会话中执行 <CommandInline command="module enable coin" /> 启用。

## 配置项

<ModuleConfig table="module_coin" />

配置表 `module_coin` 字段说明：

<ModuleConfigFields table="module_coin" />

`coin_limit` 必须大于 0，3 项结果权重均不能为负数。数值越界时命令会返回配置错误提示。

## 权限与平台能力

不限平台，命令面向所有用户开放。随机数由 `akari-bot-core` 的 `Random` 生成，按权重区间决定每次结果。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-coin" />

完全离线运行，不访问外部网络。
