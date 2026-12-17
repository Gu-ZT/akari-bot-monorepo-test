# Discord 适配器

Discord 适配器以机器人身份连接 Discord，接收服务器频道消息、私聊、表情回应和成员变动事件。

## 平台概述

适配器通过 Discord Bot Gateway 建立长连接。消息按频道划分场景，私聊会话标记为私密场景。

机器人启动时注册斜杠命令。用户在频道或私聊中使用斜杠命令时，机器人按常规命令调度处理。

## 安装

在实例目录中执行以下命令：

```sh
akaribot module add akari-bot-adapter-discord
```

安装完成后，守护进程按配置加载该适配器，并在 `bot_discord.enable = true` 时启动服务。

## 配置

<ModuleConfig table="bot_discord" secret instance="discord" />

<ModuleConfigFields table="bot_discord" />

<ModuleConfigFields table="bot_discord_secret" />

写入示例：

```sh
akaribot config set enable true --table bot_discord
akaribot config set discord_token <令牌> --table bot_discord_secret
```

## 必填信息

- `discord_token`：在 Discord Developer Portal 的 Bot 页面获取。
- 在开发者门户的 Bot 页面启用 Message Content Intent 与 Server Members Intent。未启用时，机器人无法接收消息正文与成员事件。
- 机器人需要读取频道、发送消息、管理消息以及添加表情回应的权限。

## 平台能力

<AdapterCapabilities adapter="discord" />

- 入站与出站附件按媒体类型转换为图片、音频或视频元素。
- 用户添加表情回应可触发命令处理。
- 群组管理覆盖禁止发言、踢出与封禁。

## 私聊与群聊

- 服务器频道的目标前缀是 `Discord|Channel`。
- 私聊的目标前缀是 `Discord|DM|Channel`。
- 服务器事件的目标前缀是 `Discord|Guild`。
- 私聊不需要 `@` 机器人。频道消息是否必须 `@` 机器人由 core 的 `config.mention_required` 控制。
- 机器人忽略自身和其他机器人发送的消息。

## 外部依赖

- Discord API 与 Gateway。
<!-- @include: @/_snippets/adapter-proxy.md -->
