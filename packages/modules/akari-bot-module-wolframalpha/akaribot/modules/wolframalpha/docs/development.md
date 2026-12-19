---
title: 安装与开发
---

# wolframalpha：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请执行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-wolframalpha
```

安装完成后，管理员需要在会话中执行 <CommandInline command="module enable wolframalpha" /> 启用模块。

## 配置项

<ModuleConfig table="module_wolframalpha_secret" />

配置字段说明：

<ModuleConfigFields table="module_wolframalpha_secret" />

`wolfram_alpha_appid` 已列入 `manifest.toml` 的 `credential_fields`，框架在启动时据此检查密钥是否重复。若未填写该字段，执行 2 条命令时此模块均会抛出 `ConfigValueError`，提示缺少密钥配置。

## 权限与平台能力

此模块的命令对所有用户公开，适用于全部已接入平台。

此模块声明支持的语言为英语（`en_us`）。<CommandInline command="wolframalpha" /> 命令以图片消息返回结果，目标平台需要支持发送图片。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-wolframalpha" />

此模块调用以下 WolframAlpha 外部服务接口：

- `http://api.wolframalpha.com/v1/simple`：供 <CommandInline command="wolframalpha" /> 命令获取结果图片。
- `http://api.wolframalpha.com/v1/result`：供 <CommandInline command="wolframalpha ask" /> 命令获取简短文本解答。
