---
order: 41
---

# merge

将已退役客户端的用户与场景数据迁移至目标客户端。作为隐藏模块，仅在 `retired_clients` 非空时加载。

迁移命令注册在 `bind` 模块上，此模块本身仅保留退役公告的正则触发器。

## 账号与场景迁移

### `bind merge`

<CommandUsage usage="bind merge" permission="public" :aliases="['merge']" />

仅在已退役的源客户端注册，用于生成迁移码。私聊执行时一并迁移发送者与私聊场景的数据，群聊执行时需要场景管理员权限。

### `bind merge-token`

<CommandUsage usage="bind merge-token <code>" :params="['code=另一处生成的迁移码']" permission="public" :aliases="['merge token']" />

仅在目标客户端注册，使用迁移码合并用户与场景数据。迁移码与绑定码独立存储，互不影响。

迁移操作会改写模块数据表中以平台 ID 为主键的数据，并同步场景管理员、封禁列表与消息通道。

`retired_clients` 的格式为 `<源客户端> -> <目标客户端>`。若仅填写源客户端，系统仅保留退役公告。迁移命令仅在同时填写源客户端与目标客户端时注册。
