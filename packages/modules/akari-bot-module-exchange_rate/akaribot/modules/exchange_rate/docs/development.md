---
title: 安装与开发
---

# exchange-rate：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

以下为安装此模块的命令：

```bash
akaribot module add akari-bot-module-exchange_rate
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable exchange-rate" /> 启用模块，并在配置中填写 API Key。

## 配置项

<ModuleConfig table="module_exchange_rate_secret" />

此模块包含以下密钥配置项：

<ModuleConfigFields table="module_exchange_rate_secret" />

未配置密钥时，命令会返回配置缺失的提示。

## 权限与平台能力

此模块无平台限制与特殊权限要求。

换算流程会依次发起 2 次接口请求。首次请求获取受支持的货币列表以校验货币代码，校验通过后再发起第二次请求获取换算结果。

若货币列表接口返回状态不为 `success`，机器人会返回无效货币单位的提示。仅当换算接口返回状态为 `success` 时，机器人才会发送换算结果。换算结果中的日期按会话时区格式化展示。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-exchange_rate" />

外部服务为 ExchangeRate-API（`v6.exchangerate-api.com`），提供货币列表与换算 2 个接口。
