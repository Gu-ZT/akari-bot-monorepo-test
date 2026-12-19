---
title: 安装与开发
---

# twenty-four：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请执行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-twenty_four
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable twenty-four" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对所有用户公开，适用于全部已接入平台。

## 数据表

<ModuleData />

对局状态保存在进程内存中。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-twenty_four" />

此模块的题目生成、校验与求解均在本机进程内完成。
