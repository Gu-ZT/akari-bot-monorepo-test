---
title: 安装与开发
---

# nbnhhsh：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-nbnhhsh
```

安装后，管理员需要在会话中执行 `module enable nbnhhsh` 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对普通用户开放，不要求管理员或超级用户权限。模块声明支持的语言仅包含简体中文。模块未声明平台限制，所有已接入的平台均可以使用。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-nbnhhsh" />

外部服务为 `https://lab.magiconch.com/api/nbnhhsh/guess`，请求以 JSON 格式提交待查询文本。
