---
title: 安装与开发
---

# github：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-github
```

安装后，管理员需要在会话中执行 `module enable github` 启用模块。

## 配置项

<ModuleConfig table="module_github_secret" />

<ModuleConfigFields table="module_github_secret" />

字段留空时按照匿名请求处理，速率限制较低。

## 权限与平台能力

所有命令均对普通用户开放。此模块无平台限制，所有已接入平台均可以正常使用。

查询结果会经过内容安全检查。若命中风险规则，模块将返回占位内容。`repo` 命令会发送 OpenGraph 预览图，因此对应平台需要支持图片消息。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-github" />

外部服务包括 GitHub REST API（`https://api.github.com`，提供仓库、用户与搜索接口）以及 OpenGraph 预览图服务（`https://opengraph.githubassets.com`）。
