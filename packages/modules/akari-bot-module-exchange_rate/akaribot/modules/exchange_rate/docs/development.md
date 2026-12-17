---
title: 安装与开发
---

# exchange-rate：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-exchange_rate
```

安装后，管理员需要在会话中执行 `module enable exchange-rate` 启用模块，并在配置中填写 API Key。

## 配置项

<ModuleConfig table="module_exchange_rate_secret" />

<ModuleConfigFields table="module_exchange_rate_secret" />

未配置密钥时，命令将返回配置缺失提示。

## 权限与平台能力

此模块无平台限制与特殊权限要求。

每次换算均发起 2 次接口请求。首次请求获取受支持的货币列表以校验货币代码，第二次请求获取最终换算结果。

若接口返回的状态不为 `success`，命令将返回对应的错误提示。换算结果中的时间统一按照会话时区格式化展示。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-exchange_rate" />

外部服务为 ExchangeRate-API（`v6.exchangerate-api.com`），提供货币列表与换算 2 个接口。
