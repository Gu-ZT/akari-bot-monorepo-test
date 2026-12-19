---
title: 安装与开发
---

# convert：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请运行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-convert
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable convert" /> 启用此模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块适用于所有平台，无特殊权限要求。

模块声明支持的语言为 `en_us`。启用此模块时，若会话语言未包含在支持列表中，机器人会在回复中附带提示，说明当前语言不受支持。

此模块通过 `pint` 的 `UnitRegistry` 解析并换算单位，并使用 `Decimal` 作为数值类型，避免二进制浮点运算误差。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-convert" />

所有单位换算均在本机完成，无需访问外部网络服务。
