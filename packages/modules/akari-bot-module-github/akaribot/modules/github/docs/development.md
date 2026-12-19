---
title: 安装与开发
---

# github：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

运行以下命令安装包：

```bash
akaribot module add akari-bot-module-github
```

管理员在会话中执行 <CommandInline command="module enable github" /> 后生效。

## 配置项

<ModuleConfig table="module_github_secret" />

密钥表 `module_github_secret` 包含以下字段：

<ModuleConfigFields table="module_github_secret" />

`github_pat` 留空时，请求会以匿名方式访问 GitHub API，速率限制较低。

## 权限与平台能力

全部命令均为公开权限，支持所有已接入平台。

查询结果均经过内容安全检查，未通过时返回占位内容。仓库查询会附带 OpenGraph 预览图，平台需支持图片消息。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-github" />

外部服务清单：

- GitHub REST API（`https://api.github.com`）：仓库、用户与搜索接口。
- OpenGraph 预览图服务（`https://opengraph.githubassets.com`）：仓库预览图。
