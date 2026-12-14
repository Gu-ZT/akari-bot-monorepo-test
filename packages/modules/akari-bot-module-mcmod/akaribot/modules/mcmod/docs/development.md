---
title: 安装与开发
---

# mcmod：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-mcmod
```

安装完成后，管理员需要在会话中执行 `module enable mcmod` 命令以启用该模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

`mcmod <mod_name>` 与 `mcmod details <content>` 均未声明管理员或超级用户限制，普通用户可以执行。模块未声明平台限制，`available_for` 采用默认值 `*`。

模块声明了 `support_languages=["zh_cn"]`。在非简体中文会话中启用该模块时，框架会提示语言不受支持。搜索结果页面通过 WebRender 获取，运行前需要在 core 配置中启用 `webrender.enable`。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mcmod" />

外部服务为 `search.mcmod.cn`（页面通过 WebRender 获取后由 BeautifulSoup 解析）：

- **名称搜索**：`https://search.mcmod.cn/s?key=`
- **内容搜索**：`https://search.mcmod.cn/s?filter=3&key=`
