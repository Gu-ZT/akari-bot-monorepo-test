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

此模块的命令对普通用户开放，不要求管理员或超级用户权限。模块未声明平台限制，`available_for` 使用默认值 `*`。密码计算全部在本地完成，不依赖特定平台能力。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mkey" />

模块不访问外部网络服务，密钥数据位于包内 `assets/data` 目录（`manifest.toml` 声明 `assets = "assets"`）。

计算规则：

- **机型代号映射**：`3ds` → CTR、`dsi` → TWL、`wii` → RVL、`wiiu` → WUP、`switch` → HAC。
- **算法区分**：8 位确认代码使用 CRC 算法，10 位与 6 位确认代码使用 HMAC 算法。
