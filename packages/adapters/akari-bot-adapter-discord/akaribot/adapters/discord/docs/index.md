# Discord 适配器

Discord 适配器以机器人身份连接 Discord，接收服务器频道消息、私聊消息、表情回应与成员变动事件。

## 平台概述

适配器通过 Discord Bot Gateway 建立长连接。消息按频道划分场景，私聊会话标记为私密场景。

机器人启动时注册斜杠命令。用户在频道或私聊中使用斜杠命令时，机器人会按常规命令处理。

## 安装

在实例目录中运行：

```sh
akaribot module add akari-bot-adapter-discord
```

安装完成后，守护进程按配置加载该适配器，`bot_discord.enable = true` 时启动服务。

## 配置

<ModuleConfig table="bot_discord" secret instance="discord" />

### 配置表 `bot_discord`

<ModuleConfigFields table="bot_discord" />

### 密钥表 `bot_discord_secret`

<ModuleConfigFields table="bot_discord_secret" />

启用适配器并写入机器人令牌：

```sh
akaribot config set enable true --table bot_discord
akaribot config set discord_token <令牌> --table bot_discord_secret
```

## 必填信息

在 Discord 开发者门户（Discord Developer Portal）的 Bot 页面完成以下设置：

- **令牌（`discord_token`）**：从 Bot 页面获取并写入 `bot_discord_secret`。
- **Intent 开关**：启用 Message Content Intent 与 Server Members Intent，否则无法接收消息正文与成员事件。
- **频道权限**：授予读取频道、发送消息、管理消息与添加表情回应的权限。

## 平台能力

<AdapterCapabilities adapter="discord" />

平台特性：

- 入站附件按媒体类型转换为图片、音频或视频元素，出站媒体元素以附件形式发送。
- 用户添加表情回应时可触发命令处理。
- 群组管理支持禁止发言、踢出与封禁。

## 私聊与群聊

目标前缀：

- 服务器频道：`Discord|Channel`
- 私聊：`Discord|DM|Channel`
- 服务器事件：`Discord|Guild`

触发规则：

- 私聊无需 `@` 机器人。频道消息是否必须 `@` 机器人，由 core 的 `config.mention_required` 控制。
- 机器人忽略自身和其他机器人发送的消息。

## 外部依赖

- Discord API 与 Gateway。
<!-- @include: @/_snippets/adapter-proxy.md -->
