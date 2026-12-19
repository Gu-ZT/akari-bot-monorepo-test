---
title: 安装与开发
---

# langconv：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

运行以下命令安装：

```bash
akaribot module add akari-bot-module-langconv
```

由管理员在会话中执行 <CommandInline command="module enable langconv" /> 启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

命令公开可用，适用于全部已接入平台。目标语言完全由参数决定，与当前会话语言无关。

3 个转换器在首次调用时按需加载，并在进程内缓存复用。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-langconv" />

转换全程在本地进程内完成，无需联网。
