---
title: 安装与开发
---

# hitokoto：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

安装命令：

```bash
akaribot module add akari-bot-module-hitokoto
```

由管理员在会话中执行 <CommandInline command="module enable hitokoto" /> 启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

<CommandInline command="hitokoto" /> 对所有用户开放，适用于全部已接入平台。由于回复附带链接，平台需支持 URL 消息元素。

模块支持 `zh_cn` 与 `zh_tw`。会话语言为 `zh_tw` 时，会先通过 `langconv` 将接口文本转为繁体中文再发送。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-hitokoto" />

请求一言 API（`https://v1.hitokoto.cn/`），以查询参数 `c` 传入类型代码。回复中的主页链接指向 `https://hitokoto.cn`。
