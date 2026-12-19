---
title: 安装与开发
---

# idlist：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

执行以下命令安装：

```bash
akaribot module add akari-bot-module-idlist
```

由管理员在会话中执行 <CommandInline command="module enable idlist" /> 启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

命令公开可用，支持所有已接入平台。

声明支持的语言为 `zh_cn`。匹配结果超过 5 条时，回复会通过 URL 消息元素附带完整结果页链接，平台需支持该元素。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-idlist" />

搜索请求发往 `https://idlist.projectxero.top/search`，完整结果页同样位于该站点。请求固定携带 `limit=6` 以判断是否还有更多条目，接口约定参见 caidlist 项目的 API 文档。
