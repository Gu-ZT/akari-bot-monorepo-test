---
title: 安装与开发
---

# exchange-rate：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

安装命令：

```bash
akaribot module add akari-bot-module-exchange_rate
```

管理员需在会话中执行 <CommandInline command="module enable exchange-rate" /> 启用模块，并在配置中填入 API Key。

## 配置项

<ModuleConfig table="module_exchange_rate_secret" />

密钥配置项如下：

<ModuleConfigFields table="module_exchange_rate_secret" />

未配置密钥时，调用命令会返回配置缺失提示。

## 权限与平台能力

不限平台，无额外权限要求。

单次换算会连续发起 2 次接口请求。先拉取支持的货币列表校验代码，校验通过后再请求换算结果。

货币列表接口返回状态不是 `success` 时提示无效货币单位。换算接口仅在状态为 `success` 时输出结果，其中的日期按会话时区格式化。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-exchange_rate" />

货币列表与汇率换算均调用 ExchangeRate-API（`v6.exchangerate-api.com`）。
