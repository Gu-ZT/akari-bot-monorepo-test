# 权限

本文介绍 AkariBot 的四层权限模型、代码声明方式与运行时管理命令。阅读前建议先通过[模块开发](module-development.md)了解模块与命令注册方式。

## 权限分层速查

权限由低到高分为四层，按使用场景选择对应门槛即可：

| 角色层级 | 适用场景 | 获得方式 | 代码声明参数 |
| --- | --- | --- | --- |
| 普通用户 | 面向所有聊天成员开放 | 默认角色，无需授予 | 无需声明 |
| 场景管理员 | 管理当前群组或频道行为（如启用与停用模块） | 平台原生管理员、场景自定义管理员或超级用户 | `required_admin=True` |
| 超级用户 | 控制机器人自身状态（如修改配置、重启） | 数据库 `SenderUnionInfo.superuser` 标志，或 `~auth` 单模块授权 | `required_superuser=True` |
| 基础超级用户 | 最高级别敏感操作 | `config.toml` 中 `[config].base_superuser` 名单精确匹配 | `required_base_superuser=True` |

框架按 `required_base_superuser` → `required_superuser` → `required_admin` 的顺序执行校验，任一项未通过即拒绝执行。

## 在代码中声明权限

### 模块级权限

在 `module()` 中声明的权限对模块内全部命令生效：

```python
from akaribot.core.api import module

demo = module("demo", required_admin=True)
```

说明：

- 非基础模块仍需要在场景内执行 `~module enable` 后才可使用。声明了 `required_superuser=True` 的模块仅允许超级用户启用。
- 声明了 `available_without_enable=True` 的命令不受场景启用状态限制。

### 命令级权限

`@<模块>.command()` 与 `@<模块>.regex()` 接受同名的三个布尔参数，用于为单个入口追加更严格的要求：

```python
@demo.command("export <target>", required_superuser=True)
async def _(msg, target: str):
    ...
```

命令级权限仅能在模块级权限的基础上提高要求，不能降低限制门槛。

运行时也可调用 `await msg.check_permission()` 或 `msg.check_super_user()` 执行动态判断。

### 机器人平台权限

通过 `required_bot_permissions` 声明模块在启用前要求机器人具备的平台权限：

```python
demo = module("demo", required_bot_permissions=["can_manage_messages"])
```

可选字段对应 `BotState` 属性，按类别说明如下：

| 类别 | 字段 | 含义 |
| --- | --- | --- |
| 身份与基础 | `available` / `joined` | 机器人是否可用、是否已加入当前场景 |
| 身份与基础 | `is_owner` / `is_admin` | 机器人是否为当前场景群主或管理员 |
| 消息能力 | `can_read_messages` / `can_read_all_messages` | 能否读取常规消息，或读取当前场景内的全部消息（不限于 @ 机器人） |
| 消息能力 | `can_send_messages` / `can_send_proactive_messages` | 能否回复当前消息，或主动推送消息（如定时与 RSS） |
| 消息能力 | `can_send_private_messages` / `can_react` | 能否发送私聊消息，或对消息添加表情回应 |
| 管理能力 | `can_manage_messages` | 能否撤回或管理场景消息 |
| 管理能力 | `can_manage_members` / `can_restrict_members` | 能否移除、封禁成员，或禁止成员发言 |
| 平台扩展 | `permissions.<名称>` | 校验特定平台的原生权限标识 |

说明：

- `event` 与 `regex` 模块自动附带 `can_read_all_messages`，`rss` 模块自动附带 `can_send_proactive_messages`。
- 仅当平台明确返回 `False` 时判定为缺少权限，返回 `None` 或查询失败时按未知状态放行。`~module enable all` 会跳过缺少机器人权限的模块。

## 运行时管理与授权

### 场景管理员

场景自定义管理员以 Union ID 保存在 `TargetUnionInfo.custom_admins`，同一用户绑定的多个平台账号共享该权限。

`admin` 模块提供以下命令（模块本身要求场景管理员权限）：

| 命令 | 说明 |
| --- | --- |
| `~admin add <user>` | 添加场景自定义管理员（需要与发送者处于同一平台，已是原生管理员时拒绝） |
| `~admin remove <user>` | 移除场景自定义管理员（移除自己时要求确认） |
| `~admin list` | 列出当前场景的自定义管理员 |

### 超级用户与基础超级用户

超级用户由 `superuser` 模块（别名 `su`）管理，`<user>` 必须为形如 `QQ|123456` 的完整用户 ID：

| 命令 | 说明 |
| --- | --- |
| `~superuser add <user>` | 标记为超级用户（数据库中尚无记录时先交互确认并初始化 Union） |
| `~superuser remove <user>` | 撤销超级用户标志（移除自己时要求确认） |

`base_superuser` 仅能通过 `config.toml` 的 `[config]` 表维护（支持列表或单个字符串）。

在 pre-init 阶段，名单中的账号会自动写入数据库并标记为超级用户。

<NoticeBox type="danger" title="谨慎授予超级用户">

超级用户可以执行 `~config`、`~eval`、`~restart`、`~module unload` 等高危命令，也可以通过 `~auth` 转授模块权限。

该权限仅应授予具备机器人后端与配置文件访问权限的人员。

</NoticeBox>

### 单模块授权

超级用户可通过 `auth` 模块将单个 `required_superuser` 模块的执行权授予普通用户：

| 命令 | 说明 |
| --- | --- |
| `~auth add <user> <module>` | 授予指定模块的超级用户执行权（要求确认口令，按模块名匹配） |
| `~auth remove <user> <module>` | 撤销当前发送者授予的权限 |
| `~auth list <user>` | 列出该用户持有的模块授权 |

授权记录保存在 `SenderUnionInfo.sender_data["module_auth"]`。授权者不再具备超级用户身份时，其授予的权限自动失效。

## 相关文档

- 模块声明与命令模板说明，参见[模块开发](module-development.md)。
- `check_bot_state()` 与平台原生权限实现，参见[适配器开发](adapter-development.md)。
- 权限不足问题的排查步骤，参见[常见问题](faq.md#提示权限不足)。
- 内置管理命令的完整示例，参见[内置模块](../../modules/core/docs/module.md)。
