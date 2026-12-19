---
title: 安装与开发
---

# dice：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

运行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-dice
```

安装完成后，管理员需要在会话中执行 <CommandInline command="module enable dice" /> 启用此模块。

## 配置项

<ModuleConfig table="module_dice" />

此模块的配置字段如下：

<ModuleConfigFields table="module_dice" />

除 `dice_output_digit` 外，其余配置字段均必须大于 0，否则机器人会在执行命令时返回配置错误提示。

当 `dice_output_digit` 大于 0 时，超过该位数的数值会使用科学计数法输出。将其设为 0 或负数时，数值按完整整数输出。

## 权限与平台能力

`set` 与 `rule` 子命令需要会话管理员权限。若目标平台支持 Markdown，模块会将表达式中的 `*` 转义，避免被渲染为格式标记。

## 数据表

<ModuleData />

会话默认面数（`dice_default_sides`）与判定方向（`dice_dc_reversed`）保存在 core 的 Union 数据中。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-dice" />

`numpy` 用于对点数排序以获取最高值或最低值，`simpleeval` 用于计算表达式。所有投掷与表达式计算均在本机完成，无需访问外部网络服务。
