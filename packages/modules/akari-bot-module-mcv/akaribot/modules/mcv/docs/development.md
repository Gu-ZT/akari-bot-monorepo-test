---
title: 安装与开发
---

# mcv：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-mcv
```

安装完成后，管理员在会话中执行 <CommandInline command="module enable mcv" /> 启用。

## 配置项

<ModuleConfig />

是否请求 Google Play 取决于 core 探测到的出口 IP 国家，无需额外配置。探测结果为 `China` 时跳过 Google Play 查询，尚未探测到国家时仍会请求。

## 权限与平台能力

<CommandInline command="mcv" /> 与 <CommandInline command="mcv mcbv" /> 对所有用户开放，适用于全部已接入平台（`available_for` 使用默认值 `*`）。运行环境需要能访问 Mojang、Google Play 与 `store.rg-adguard.net`。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mcv" />

调用的外部接口：

- **`piston-meta.mojang.com`**：提供 Minecraft：Java 版版本清单。
- **Google Play**：读取 `com.mojang.minecraftpe` 的版本号。
- **`store.rg-adguard.net`**：查询 Microsoft Store 商品 `9NBLGGH2JHXJ` 的发布预览通道（RP）安装包版本。
