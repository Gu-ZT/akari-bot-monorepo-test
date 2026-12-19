# QQ 机器人（官方）适配器

QQ 机器人（官方）适配器通过 QQ 开放平台的官方机器人接口，接入群聊、私聊和服务器频道。

## 平台概述

适配器使用 AppID 与 AppSecret 登录 QQ 开放平台。默认通过 WebSocket 网关接收事件，也可以启用 Webhook 模式，由平台通过回调推送事件。

会话分为群聊、好友单聊（C2C）、服务器频道与频道私聊。适配器启动时会按默认语言同步全局菜单与命令面板。

## 安装

请在实例目录中执行以下命令：

```sh
akaribot module add akari-bot-adapter-qqbot
```

安装完成后，守护进程按配置加载该适配器，并在 `bot_qqbot.enable = true` 时启动服务。

## 配置

<ModuleConfig table="bot_qqbot" secret instance="qqbot" />

完整配置字段与默认值参见[配置项](config.md)。

可选补充字段：

- `qq_bot_openid`：机器人自身的 OpenID，用于在群聊中识别 `@` 机器人的消息。
- `qq_bot_certified`：机器人是否已通过企业或个人认证，未认证时主动消息配额更低。
- `qq_bot_uid`：会话数据中携带的机器人用户唯一标识（UID），按平台提供的信息填写。
- `qq_bot_qqnum`：会话数据中携带的机器人 QQ 号，按平台提供的信息填写。

## 必填信息

- `qq_bot_appid`：在 QQ 开放平台的机器人管理页获取的 AppID。
- `qq_bot_secret`：与 `qq_bot_appid` 对应的 AppSecret。2 项共同确定 1 个机器人账号。

## 监听地址与端口

仅在 `qq_use_webhook = true` 时启用监听。默认值定义在 `config/global/bot_qqbot.global.toml` 中，可在 `config/bot_qqbot.toml` 中覆盖。

相关配置项：

- `qq_webhook_host`：监听地址（默认 `0.0.0.0`）。
- `qq_webhook_port`：监听端口（默认 `8080`）。
- `qq_webhook_path`：回调路径（默认 `/`），需要与开放平台配置的回调地址一致。

Webhook 模式下由平台通过 HTTP 回调推送事件。适配器提供 HTTP 服务，公网访问由反向代理处理 HTTPS 加密。

## 平台能力

<AdapterCapabilities adapter="qqbot" />

补充说明：

- Markdown、Markdown 扩展、按钮交互、操作文本与消息节点在运行时由 `qq_use_markdown` 控制。服务器频道始终按纯文本发送。
- 适配器按会话类型提供不同的输入状态提示：
  - 服务器频道：为触发消息添加回应表情。
  - C2C 单聊：调用平台原生输入状态接口。
  - 群聊：超时未回复时发送临时提示消息，处理完成后自动撤回。
- 权限组仅在服务器频道中可用。

## 私聊与群聊

- 群聊的目标前缀是 `QQBot|Group`，C2C 单聊是 `QQBot|C2C`，服务器频道是 `QQBot|Guild`，频道私聊是 `QQBot|Direct`。
- 机器人始终会处理群聊中 `@` 机器人的消息。
- 未获得“读取全部消息”权限时，平台仅推送 `@` 机器人的群消息。获得该权限后，机器人也会处理常规群消息。
- 群聊 `@` 消息仅启用部分能力，其中 RSS 订阅推送与全量消息读取处于停用状态。
- 启用 Markdown 后，仍可以在会话中停用渲染。停用时，按钮、操作文本与消息节点同步停用。
- 将 `qq_private_bot` 设为 `true` 时，适配器以私域机器人（可接收频道全部消息而非仅 `@` 消息的机器人类型）身份订阅服务器全量消息事件。
- 适配器按目标与消息 ID 对重复投递的消息去重。

## 外部依赖

- QQ 开放平台 API 与事件推送。
- 可选 S3 兼容对象存储。Markdown 图片上传失败时，改用对象存储生成的公开访问链接。
- Webhook 模式需要可从公网访问的 HTTPS 反向代理。
<!-- @include: @/_snippets/adapter-proxy.md -->
