---
title: 安装与开发
---

# mojang-status：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-mojang_status
```

管理员在会话中执行 <CommandInline command="module enable mojang-status" /> 后启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

命令对所有用户开放，适用于全部已接入平台。3 个接口按顺序请求，结果合并为单条消息返回。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-mojang_status" />

检查对象如下，每个接口每轮仅请求 1 次（`attempt=1`）：

- `https://api.mojang.com`：玩家信息
- `https://sessionserver.mojang.com`：正版验证
- `https://api.minecraftservices.com`：Mojang 服务

状态判定规则：

- HTTP 200 或 400 至 409：判定为在线。
- 5xx 响应或连接失败：由 `request_url` 转换为外部服务异常，交由框架按外部服务错误处理。
- 其余状态码：判定为未知。
