# KOOK 适配器

KOOK 适配器以机器人身份连接 KOOK 开放平台，接入服务器频道、私聊和成员事件。

## 平台概述

适配器通过 KOOK 开放平台网关建立长连接。消息来自服务器频道或私聊，频道消息按 KOOK Markdown（KMD）解析。

服务器成员的加入和退出事件由网关推送。

## 安装

在实例目录内执行：

```sh
akaribot module add akari-bot-adapter-kook
```

安装完成后，守护进程按配置加载该适配器，并在 `bot_kook.enable = true` 时启动服务。

## 配置

<ModuleConfig table="bot_kook" secret instance="kook" />

<ModuleConfigFields table="bot_kook" />

<ModuleConfigFields table="bot_kook_secret" />

写入示例：

```sh
akaribot config set enable true --table bot_kook
akaribot config set kook_token <令牌> --table bot_kook_secret
```

## 必填信息

- `kook_token`：在 KOOK 开发者平台的机器人页面获取。
- 首先将机器人邀请至目标服务器。机器人需要读取消息、发送消息以及撤回消息的权限。

## 平台能力

<AdapterCapabilities adapter="kook" />

- 出站支持发送图片、音频与视频，入站仅处理文本与图片。
- 消息按 KOOK Markdown（KMD）渲染，链接按 Markdown 格式发送。
- 频道与私聊的表情回应事件均可触发命令处理。
- 发送前的内容审核由 core 配置 `config.enable_dirty_check` 控制。

## 私信与群聊

- 服务器频道的目标前缀是 `KOOK|Group`。
- 私聊的目标前缀是 `KOOK|Person`。
- 服务器事件的目标前缀是 `KOOK|Guild`。
- 私聊不需要 `@` 机器人。频道消息是否必须 `@` 机器人由 core 的 `config.mention_required` 控制。
- 适配器对频道消息仅处理文本和图片。

## 外部依赖

- KOOK 开放平台 API 与 Gateway。
<!-- @include: @/_snippets/adapter-proxy.md -->
