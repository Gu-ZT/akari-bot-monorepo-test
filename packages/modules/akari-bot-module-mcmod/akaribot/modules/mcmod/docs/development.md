---
title: 安装与开发
---

# mcmod：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请执行以下命令安装该模块：

```bash
akaribot module add akari-bot-module-mcmod
```

安装完成后，管理员需要在会话中执行 <CommandInline command="module enable mcmod" /> 启用该模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

该模块的权限与运行要求如下：

- 命令 <CommandInline command="mcmod <mod_name>" /> 与 <CommandInline command="mcmod details <content>" /> 对所有用户开放，适用于全部已接入平台（`available_for` 使用默认值 `*`）。
- 该模块声明了 `support_languages=["zh_cn"]`。在非简体中文会话中启用时，框架会提示语言不受支持。
- 该模块通过 WebRender 获取搜索结果页面，运行前需要在 core 配置中启用 `webrender.enable`。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mcmod" />

该模块访问外部服务 `search.mcmod.cn`，通过 WebRender 获取搜索结果页面，再由 BeautifulSoup 解析条目内容。使用的搜索接口如下：

- **名称搜索**：`https://search.mcmod.cn/s?key=`
- **内容搜索**：`https://search.mcmod.cn/s?filter=3&key=`
