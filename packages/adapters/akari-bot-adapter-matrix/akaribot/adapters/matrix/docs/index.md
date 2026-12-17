# Matrix 适配器

Matrix 适配器以机器人账号登录 Matrix 主服务器（Homeserver），通过客户端同步协议接收房间消息。

## 平台概述

适配器使用访问令牌恢复登录，持续同步房间事件。适配器会自动接受房间邀请，并将房间消息、成员变动和表情回应转换为会话事件。

适配器会忽略消息编辑和 `m.notice` 消息。

## 安装

在实例目录中执行以下命令：

```sh
akaribot module add akari-bot-adapter-matrix
```

安装完成后，守护进程按配置加载该适配器，并在 `bot_matrix.enable = true` 时启动服务。

## 配置

<ModuleConfig table="bot_matrix" secret instance="matrix" />

完整配置字段与默认值参见[配置项](config.md)。

## 必填信息

- `matrix_homeserver`：机器人账号所属主服务器地址，末尾不得包含斜杠。
- `matrix_user`：形如 `@name:server` 的完整用户 ID。
- `matrix_token` 与 `matrix_device_id`：同一登录会话的访问令牌与设备 ID，两者必须来自同一设备。

此外，`matrix_device_name` 支持自定义填写，启动时适配器会将其设置为设备的显示名称。

## 平台能力

<AdapterCapabilities adapter="matrix" />

- 媒体附件分别按 `m.image`、`m.audio` 与 `m.video` 转换。
- `m.reaction` 事件可触发命令处理。
- 引用回复支持富回复与线程根消息。
- 消息撤回通过 `redact` 接口删除消息。

## 私聊与群聊

- 所有入站消息的目标前缀都是 `Matrix|Room`，按房间场景处理。
- 私聊使用仅包含双方的房间。发送私聊消息时，适配器先查找与该用户的私聊房间，未找到时自动创建。
- 房间消息以机器人完整用户 ID 开头时，视为 `@` 机器人。是否必须 `@` 机器人由 core 的 `config.mention_required` 控制。

## 外部依赖

- Matrix 主服务器。
- 端到端加密为可选功能，运行环境安装 olm 后才会启用。设置 `matrix_megolm_backup_passphrase` 后，客户端关闭时会将 Megolm 密钥备份导出至 `data/private/matrix/megolm_backup/`。
<!-- @include: @/_snippets/adapter-proxy.md -->
