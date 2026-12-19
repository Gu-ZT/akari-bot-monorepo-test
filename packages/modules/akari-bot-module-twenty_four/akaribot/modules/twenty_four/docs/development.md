---
title: 安装与开发
---

# twenty-four：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-twenty_four
```

管理员在会话中执行 <CommandInline command="module enable twenty-four" /> 后启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

命令对所有用户开放，适用于全部已接入平台。

## 数据表

<ModuleData />

对局状态保存在进程内存中。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-twenty_four" />

题目生成、校验与求解均在本机进程内完成。
