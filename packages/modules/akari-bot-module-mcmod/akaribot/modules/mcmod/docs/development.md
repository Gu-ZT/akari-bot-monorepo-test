---
title: 安装与开发
---

# mcmod：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

在实例中安装模块：

```bash
akaribot module add akari-bot-module-mcmod
```

随后由管理员在会话中执行 <CommandInline command="module enable mcmod" /> 启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

- <CommandInline command="mcmod <mod_name>" /> 与 <CommandInline command="mcmod details <content>" /> 对所有用户开放，适用于全部已接入平台（`available_for` 使用默认值 `*`）。
- 声明了 `support_languages=["zh_cn"]`，在非简体中文会话中启用时会提示语言不受支持。
- 搜索结果页面通过 WebRender 抓取，实例需在 core 配置中启用 `webrender.enable`。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mcmod" />

模块通过 WebRender 访问 `search.mcmod.cn`，再交由 BeautifulSoup 解析条目内容。搜索地址如下：

- **名称搜索**：`https://search.mcmod.cn/s?key=`
- **内容搜索**：`https://search.mcmod.cn/s?filter=3&key=`
