---
title: 安装与开发
---

# idlist：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

执行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-idlist
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable idlist" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对所有用户公开。此模块支持所有已接入的平台。

此模块声明支持的语言为 `zh_cn`。若匹配结果超过 5 条，此模块会通过 URL 消息元素附带完整结果页面的链接，因此目标平台需要支持该消息元素。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-idlist" />

此模块调用外部查询接口 `https://idlist.projectxero.top/search`，完整结果页面也由该站点提供。每次查询均附带 `limit=6` 参数，用于判断是否存在更多结果。接口格式约定参见 caidlist 项目的 API 文档。
