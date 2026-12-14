---
title: 安装与开发
---

# 3dsdb：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-threedsdb
```

安装后，管理员需要在会话中执行 `module enable 3dsdb` 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对普通用户开放，不要求管理员或超级用户权限。模块未声明平台限制，所有已接入的平台均可以使用。结果以文本消息返回。

## 数据表

<ModuleData />

应用清单以只读 JSON 文件形式随模块安装包分发，位于 `assets/data/list_JP.json`、`list_TW.json`、`list_KR.json`、`list_US.json` 与 `list_GB.json`。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-threedsdb" />

此模块不访问外部网络服务。
