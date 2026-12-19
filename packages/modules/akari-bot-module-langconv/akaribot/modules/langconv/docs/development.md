---
title: 安装与开发
---

# langconv：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请运行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-langconv
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable langconv" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对所有用户开放，可以在所有已接入平台上正常使用。转换目标完全由命令参数指定，适用于任意会话语言。

3 个转换器在首次调用时按需加载，并在进程内复用。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-langconv" />

所有文本转换均在本机进程内完成，无需访问外部网络服务。
