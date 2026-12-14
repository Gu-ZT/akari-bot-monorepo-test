---
title: 安装与开发
---

# mcv：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

本页说明 mcv 的安装、配置、数据表与运行依赖。

## 安装

```bash
akaribot module add akari-bot-module-mcv
```

安装完成后，管理员可以在会话中执行 `module enable mcv` 启用模块。

## 配置项

<ModuleConfig />

是否查询 Google Play 取决于 core 探测到的出口 IP 所在国家，该项不属于模块配置。国家代码为 `China` 时模块跳过 Google Play 查询，尚未探测到国家时仍会尝试请求 Google Play。

## 权限与平台能力

`mcv` 与 `mcv mcbv` 两条命令均未声明管理员或超级用户限制，普通用户可以直接执行。模块未声明平台限制，`available_for` 使用默认值 `*`。执行查询时，运行环境的网络需要能够访问 Mojang、Google Play 与 `store.rg-adguard.net`。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mcv" />

外部服务接口如下：

- **`piston-meta.mojang.com`**：提供 Java 版版本清单。
- **Google Play**：提供 `com.mojang.minecraftpe` 版本号。
- **`store.rg-adguard.net`**：查询 Microsoft Store 商品 `9NBLGGH2JHXJ` 的 RP 环安装包版本。
