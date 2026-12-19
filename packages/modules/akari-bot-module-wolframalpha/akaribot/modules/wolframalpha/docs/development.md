---
title: 安装与开发
---

# wolframalpha：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-wolframalpha
```

管理员在会话中执行 <CommandInline command="module enable wolframalpha" /> 后启用。

## 配置项

<ModuleConfig table="module_wolframalpha_secret" />

配置表字段：

<ModuleConfigFields table="module_wolframalpha_secret" />

`wolfram_alpha_appid` 已列入 `manifest.toml` 的 `credential_fields`，框架启动时会检查密钥是否重复。该字段为空时，2 条命令均会抛出 `ConfigValueError`。

## 权限与平台能力

命令对所有用户开放，适用于全部已接入平台，支持语言为英语（`en_us`）。<CommandInline command="wolframalpha" /> 返回图片消息，目标平台需支持发送图片。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-wolframalpha" />

调用的 WolframAlpha 接口：

- `http://api.wolframalpha.com/v1/simple`：供 <CommandInline command="wolframalpha" /> 获取结果图片。
- `http://api.wolframalpha.com/v1/result`：供 <CommandInline command="wolframalpha ask" /> 获取简短文本解答。
