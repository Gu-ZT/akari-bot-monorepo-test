# KOOK 适配器

KOOK 适配器以机器人身份连接 KOOK 开放平台，接入服务器频道、私聊和成员事件。

## 平台概述

适配器通过 KOOK 开放平台网关建立长连接。消息来自服务器频道或私聊，频道消息按 KOOK Markdown（KMD）解析。

服务器成员的加入和退出事件由网关推送。

## 安装

在实例目录中运行：

```sh
akaribot module add akari-bot-adapter-kook
```

安装完成后，守护进程按配置加载该适配器，`bot_kook.enable = true` 时启动服务。

## 配置

<ModuleConfig table="bot_kook" secret instance="kook" />

### 配置表 `bot_kook`

<ModuleConfigFields table="bot_kook" />

### 密钥表 `bot_kook_secret`

<ModuleConfigFields table="bot_kook_secret" />

启用适配器并写入机器人令牌：

```sh
akaribot config set enable true --table bot_kook
akaribot config set kook_token <令牌> --table bot_kook_secret
```

## 必填信息

- **令牌（`kook_token`）**：从 KOOK 开发者平台的机器人页面获取并写入 `bot_kook_secret`。
- **服务器权限**：使用前将机器人邀请至目标服务器，并授予读取消息、发送消息与撤回消息的权限。

## 平台能力

<AdapterCapabilities adapter="kook" />

平台特性：

- 出站支持发送图片、音频与视频，入站仅处理文本与图片。
- 消息按 KMD 格式渲染，链接按 Markdown 格式发送。
- 频道与私聊的表情回应事件均可触发命令处理。
- 发送前的内容审核由 core 配置 `config.enable_dirty_check` 控制。

## 私聊与群聊

目标前缀：

- 服务器频道：`KOOK|Group`
- 私聊：`KOOK|Person`
- 服务器事件：`KOOK|Guild`

私聊无需 `@` 机器人。频道消息是否必须 `@` 机器人由 core 配置 `config.mention_required` 控制。

## 外部依赖

- KOOK 开放平台 API 与网关。
<!-- @include: @/_snippets/adapter-proxy.md -->
