---
title: 安装与开发
---

# dice：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

安装命令：

```bash
akaribot module add akari-bot-module-dice
```

由管理员在会话中执行 <CommandInline command="module enable dice" /> 启用。

## 配置项

<ModuleConfig table="module_dice" />

配置表 `module_dice` 包含以下字段：

<ModuleConfigFields table="module_dice" />

除 `dice_output_digit` 外，其余字段值均必须大于 0，否则命令执行时会提示配置错误。

`dice_output_digit` 大于 0 时，超出该位数的结果改按科学计数法展示。设为 0 或负数时输出完整整数。

## 权限与平台能力

`set` 与 `rule` 子命令需要会话管理员权限。在支持 Markdown 的平台上，表达式中的 `*` 会先转义以防被渲染成格式标记。

## 数据表

<ModuleData />

会话默认面数（`dice_default_sides`）与判定方向（`dice_dc_reversed`）存放在 core 的 Union 数据中。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-dice" />

`numpy` 负责点数排序以提取极值，`simpleeval` 负责表达式求值。所有投掷与计算均在本地完成，无外部网络依赖。
