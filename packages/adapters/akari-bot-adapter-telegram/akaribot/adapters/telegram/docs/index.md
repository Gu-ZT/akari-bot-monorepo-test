# Telegram 适配器

Telegram 适配器以机器人身份接入 Telegram 私聊、群组、超级群组与频道。

## 平台概述

适配器通过 Telegram Bot API 长轮询接收更新，不需要公网地址或本地端口。

消息按聊天类型区分场景，支持文本、图片、音频、视频与文档。按钮回调与行内查询均作为命令处理。

## 安装

在实例目录中执行以下命令：

```sh
akaribot module add akari-bot-adapter-telegram
```

安装完成后，守护进程按配置加载该适配器，并在 `bot_telegram.enable = true` 时启动服务。

## 配置

<ModuleConfig table="bot_telegram" secret instance="telegram" />

<ModuleConfigFields table="bot_telegram" />

<ModuleConfigFields table="bot_telegram_secret" />

写入示例：

```sh
akaribot config set enable true --table bot_telegram
akaribot config set telegram_token <令牌> --table bot_telegram_secret
```

## 必填信息

- `telegram_token`：通过 BotFather 创建机器人后获取。
- 机器人需要位于目标群组中，并具备读取消息、发送消息、删除消息与限制成员的权限。
- 使用自建 Bot API 服务时填写 `telegram_api_url`，该地址作为 API 基础地址。

## 平台能力

<AdapterCapabilities adapter="telegram" />

- 文档附件按 MIME 类型归入图片、音频或视频。
- 按钮回调与行内查询均可触发命令。
- 群组管理覆盖禁止发言、踢出与封禁。

## 私聊与群聊

- 私聊的目标前缀为 `Telegram|Private`，群组为 `Telegram|Group`，超级群组为 `Telegram|Supergroup`，频道为 `Telegram|Channel`。
- 私聊无需提及（`@`）机器人。其他聊天场景是否必须 `@` 机器人由 core 的 `mention_required` 控制。
- 匿名管理员的消息与以频道身份发言的消息均无用户来源，适配器直接忽略。

## 外部依赖

- Telegram Bot API，或通过 `telegram_api_url` 指定的自建 Bot API 服务。
<!-- @include: @/_snippets/adapter-proxy.md -->
