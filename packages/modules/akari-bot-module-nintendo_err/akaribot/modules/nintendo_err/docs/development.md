---
title: 安装与开发
---

# nintendo-err：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-nintendo_err
```

安装后，管理员需要在会话中执行 `module enable nintendo-err` 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对普通用户开放，不要求管理员或超级用户权限。模块未声明平台限制，所有已接入的平台均可以使用。结果以嵌入卡片返回，字段名称与说明文本按收录数据原样展示。

## 数据表

<ModuleData />

错误代码数据随模块安装包分发。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-nintendo_err" />

此模块不访问外部网络服务。错误代码数据来自包内的 `ctr_support.py`、`ctr_results.py`、`wiiu_support.py`、`wiiu_results.py` 与 `switch.py`。
