---
title: 安装与开发
---

# hitokoto：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请使用以下命令安装此模块：

```bash
akaribot module add akari-bot-module-hitokoto
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable hitokoto" /> 启用此模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

<CommandInline command="hitokoto" /> 命令对所有用户开放，此模块适用于所有已接入平台。由于回复内容包含链接，运行平台需要支持 URL 消息元素。

此模块声明支持 `zh_cn` 与 `zh_tw` 2 种语言。会话语言为 `zh_tw` 时，此模块会先通过 `langconv` 将接口返回的文本字段转换为繁体中文，再发送消息。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-hitokoto" />

此模块调用一言 API（`https://v1.hitokoto.cn/`），并通过查询参数 `c` 传递类型代码。回复中的链接指向一言主页（`https://hitokoto.cn`）。
