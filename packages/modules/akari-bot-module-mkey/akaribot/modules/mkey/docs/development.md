---
title: 安装与开发
---

# mkey：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-mkey
```

安装后，管理员需要在会话中执行 `module enable mkey` 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对所有用户开放，适用于全部已接入平台（`available_for` 使用默认值 `*`）。密码计算全部在本机离线完成。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mkey" />

密钥数据随模块安装包存放在 `assets/data` 目录中（由 `manifest.toml` 的 `assets = "assets"` 声明），密码计算全部在本机完成。

计算规则：

- **机型代号映射**：`3ds` → CTR、`dsi` → TWL、`wii` → RVL、`wiiu` → WUP、`switch` → HAC。
- **算法区分**：8 位确认代码使用循环冗余校验（CRC）算法，10 位与 6 位确认代码使用基于哈希的消息认证码（HMAC）算法。
