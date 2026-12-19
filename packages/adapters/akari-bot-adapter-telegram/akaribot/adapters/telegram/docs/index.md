# Telegram 适配器

Telegram 适配器以机器人身份接入 Telegram 私聊、群组、超级群组与频道。

## 平台概述

适配器通过 Telegram Bot API 长轮询接收更新，无需公网地址或本机监听端口。

消息按聊天类型区分场景，支持文本、图片、音频、视频与文档。按钮回调与行内查询均作为命令处理。

## 安装

在实例目录中执行以下命令：

```sh
akaribot module add akari-bot-adapter-telegram
```

安装完成后，守护进程按配置加载该适配器，并在 `bot_telegram.enable = true` 时启动服务。

## 配置

<ModuleConfig table="bot_telegram" secret instance="telegram" />

公开配置表 `bot_telegram` 包含以下字段：

<ModuleConfigFields table="bot_telegram" />

密钥配置表 `bot_telegram_secret` 包含以下字段：

<ModuleConfigFields table="bot_telegram_secret" />

以下示例通过 CLI 启用适配器并设置机器人令牌：

```sh
akaribot config set enable true --table bot_telegram
akaribot config set telegram_token <令牌> --table bot_telegram_secret
```

## 必填信息

配置机器人接入时涉及以下字段：

- `telegram_token`：通过 BotFather 创建机器人后获取。
- `telegram_api_url`：使用自建 Bot API 服务时填写，作为 API 基础地址。使用官方服务时可不填写。

在群组中使用时，需要将机器人加入目标群组，并授予读取消息、发送消息、删除消息与限制成员的权限。

## 平台能力

<AdapterCapabilities adapter="telegram" />

平台特性补充说明：

- 文档附件按多用途互联网邮件扩展（MIME）类型归入图片、音频或视频。
- 按钮回调与行内查询均可触发命令。
- 群组管理支持禁止发言、踢出与封禁。

## 私聊与群聊

- 私聊的目标前缀为 `Telegram|Private`，群组为 `Telegram|Group`，超级群组为 `Telegram|Supergroup`，频道为 `Telegram|Channel`。
- 私聊中无需 `@` 机器人。其他聊天场景是否必须 `@` 机器人，由 core 的 `config.mention_required` 控制。
- 以匿名管理员或频道身份发送的消息均缺少用户来源，适配器直接忽略。

## 外部依赖

- Telegram Bot API，或通过 `telegram_api_url` 指定的自建 Bot API 服务。
<!-- @include: @/_snippets/adapter-proxy.md -->
