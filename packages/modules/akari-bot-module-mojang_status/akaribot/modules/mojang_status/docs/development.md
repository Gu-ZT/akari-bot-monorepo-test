---
title: 安装与开发
---

# mojang-status：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请运行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-mojang_status
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable mojang-status" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对所有用户开放，适用于全部已接入平台。此命令依次请求 3 个接口，将 3 项结果整合在单条消息中返回。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mojang_status" />

此模块会请求以下 3 个外部接口：

- `https://api.mojang.com`：玩家信息
- `https://sessionserver.mojang.com`：正版验证
- `https://api.minecraftservices.com`：Mojang 服务

每个接口仅请求 1 次（`attempt=1`）。状态判定规则如下：

- 响应状态码为 200 或 400 至 409 时，判定为在线。
- 5xx 响应与连接失败会被 `request_url` 转换为外部服务异常，由框架按外部服务错误处理。
- 其余状态码判定为未知。
