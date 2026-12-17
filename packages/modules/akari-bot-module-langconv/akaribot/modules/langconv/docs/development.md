---
title: 安装与开发
---

# langconv：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-langconv
```

安装后，管理员需要在会话中执行 `module enable langconv` 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

命令对普通用户开放。此模块无平台限制，所有已接入平台均可以正常使用。

此模块未限制会话语言。转换目标完全由命令参数指定，与当前会话语言无关。3 个转换器在首次调用时按需加载，并在进程内复用。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-langconv" />

转换在进程内完成，此模块不使用外部网络服务。
