---
title: 安装与开发
---

# convert：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

安装命令：

```bash
akaribot module add akari-bot-module-convert
```

由管理员在会话中执行 <CommandInline command="module enable convert" /> 启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

适用于所有平台，无额外权限要求。

声明支持的语言为 `en_us`。会话语言不在支持列表内时，机器人会在启用时附带语言不受支持的提示。

单位解析与换算基于 `pint` 的 `UnitRegistry`，数值采用 `Decimal` 以规避二进制浮点误差。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-convert" />

所有换算均在本地完成，不依赖外部网络。
