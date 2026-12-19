---
title: 安装与开发
---

# github：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请运行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-github
```

安装完成后，管理员需要在会话中执行 <CommandInline command="module enable github" /> 启用此模块。

## 配置项

<ModuleConfig table="module_github_secret" />

以下为该配置表包含的配置项：

<ModuleConfigFields table="module_github_secret" />

当 `github_pat` 为空时，模块发送匿名请求访问 GitHub API，速率限制较低。

## 权限与平台能力

所有命令均为公开权限，对所有用户开放。此模块无平台限制，所有已接入平台均可以正常使用。

查询结果会经过内容安全检查。未通过检查时，模块返回占位内容。查询仓库时，模块会发送 OpenGraph 预览图，因此对应平台需要支持图片消息。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-github" />

此模块访问以下外部服务：

- GitHub REST API（`https://api.github.com`）：提供仓库、用户与搜索接口。
- OpenGraph 预览图服务（`https://opengraph.githubassets.com`）：提供仓库预览图。
