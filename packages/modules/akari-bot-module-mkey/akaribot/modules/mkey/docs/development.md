---
title: 安装与开发
---

# mkey：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

执行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-mkey
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable mkey" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对所有用户开放，适用于全部已接入平台（`available_for` 使用默认值 `*`）。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mkey" />

密钥数据随模块安装包存放在 `assets/data` 目录中，资源目录在 `manifest.toml` 中通过 `assets = "assets"` 声明。所有密码计算均在本机离线完成，无需访问外部网络服务。

计算规则：

- **机型代号映射**：`3ds` → `CTR`、`dsi` → `TWL`、`wii` → `RVL`、`wiiu` → `WUP`、`switch` → `HAC`。
- **算法区分**：8 位确认代码使用循环冗余校验（CRC）算法，6 位与 10 位确认代码使用基于哈希的消息认证码（HMAC）算法。
