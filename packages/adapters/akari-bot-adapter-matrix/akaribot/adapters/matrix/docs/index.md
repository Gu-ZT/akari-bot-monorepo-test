# Matrix 适配器

Matrix 适配器以机器人账号登录 Matrix 主服务器（Homeserver），通过客户端同步协议收发房间消息。

## 平台概述

适配器使用访问令牌恢复登录，并持续同步房间事件。收到房间邀请时，适配器会自动加入房间。入站的房间消息与表情回应会转换为会话，成员变动会转换为核心事件。

适配器会忽略消息编辑事件和 `m.notice` 消息。

## 安装

请在实例目录中执行以下命令：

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
- `matrix_token`：机器人账号的访问令牌。
- `matrix_device_id`：与 `matrix_token` 属于同一登录会话的设备 ID，两者必须来自同一设备。

可选字段 `matrix_device_name` 支持自定义填写，启动时适配器会将其设置为当前设备的显示名称。

## 平台能力

<AdapterCapabilities adapter="matrix" />

说明：

- 媒体附件分别按 `m.image`、`m.audio` 与 `m.video` 转换。
- `m.reaction` 事件可触发命令处理。
- 引用回复支持富回复与线程根消息。
- 撤回消息通过 Matrix 的 `redact` 接口实现。

## 私聊与群聊

- 所有入站消息的目标前缀均为 `Matrix|Room`，按房间场景处理。
- 私聊使用仅包含双方的房间。发送私聊消息时，适配器先查找与该用户的私聊房间，未找到时自动创建。
- 房间消息以机器人完整用户 ID 开头时，适配器会将其视为 `@` 机器人。是否必须 `@` 机器人由 core 的 `config.mention_required` 控制。

## 外部依赖

- Matrix 主服务器。
- 端到端加密为可选功能，运行环境安装 `olm` 后才会启用。设置 `matrix_megolm_backup_passphrase` 后，客户端关闭时会将 Megolm 密钥备份导出至 `data/private/matrix/matrix_store/megolm_backup/`。
<!-- @include: @/_snippets/adapter-proxy.md -->
