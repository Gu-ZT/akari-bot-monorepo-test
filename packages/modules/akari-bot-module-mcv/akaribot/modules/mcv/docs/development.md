---
title: 安装与开发
---

# mcv：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

本页说明 `mcv` 的安装、配置、权限、数据表与运行依赖。

## 安装

执行以下命令安装 `mcv` 模块：

```bash
akaribot module add akari-bot-module-mcv
```

安装完成后，管理员可以在会话中执行 <CommandInline command="module enable mcv" /> 启用模块。

## 配置项

<ModuleConfig />

是否查询 Google Play 取决于 core 探测到的出口 IP 所在国家，无需在模块中配置。若探测到的国家为 `China`，模块会跳过 Google Play 查询。若尚未探测到国家，模块仍会尝试请求 Google Play。

## 权限与平台能力

<CommandInline command="mcv" /> 与 <CommandInline command="mcv mcbv" /> 2 条命令对所有用户开放，适用于全部已接入平台（`available_for` 使用默认值 `*`）。执行查询时，运行环境需要能够访问 Mojang、Google Play 与 `store.rg-adguard.net`。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mcv" />

外部服务接口如下：

- **`piston-meta.mojang.com`**：提供 Minecraft：Java 版的版本清单。
- **Google Play**：提供 `com.mojang.minecraftpe` 的版本号。
- **`store.rg-adguard.net`**：用于查询 Microsoft Store 商品 `9NBLGGH2JHXJ` 的发布预览通道（RP）安装包版本。
