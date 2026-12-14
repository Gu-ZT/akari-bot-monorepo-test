# 消息 API 参考

本文列出模块处理函数可用的会话接口、消息链与消息元素，所有符号均从 `akaribot.core.api` 导入。若尚未创建过模块，建议先阅读[模块开发](module-development.md)。

## 高频操作速查

编写命令处理函数时，最常使用以下三类能力：

- **读取上下文**：通过 `msg.session_info` 获取平台、场景、发送者、语言、时区与平台能力标志。
- **发送回复**：调用 `await msg.send_message(...)` 发送中间结果，调用 `await msg.finish(...)` 发送最终结果并结束会话。
- **等待交互**：调用 `msg.wait_confirm()`、`msg.wait_next_message()`、`msg.wait_reply()` 或 `msg.wait_anyone()` 收集后续回复。

## 会话对象

模块处理函数接收 `Bot.MessageSession` 实例，用于访问当前会话快照与解析状态：

| 字段或属性 | 说明 |
| --- | --- |
| `session_info` | `SessionInfo` 快照，包含目标、发送者、平台能力、语言与权限 |
| `sent` / `trigger_msg` | 已发送消息链列表（默认为空列表） / 解析器处理后的触发文本 |
| `matched_msg` / `parsed_msg` | 正则或事件匹配结果 / 命令参数解析结果（无模板时可能为 `None`） |
| `t` / `t_str` / `target` | 按会话语言翻译键或文本（`target` 已弃用，等价于 `session_info`） |

`msg.session_info` 常用字段如下：

| 字段 | 说明 |
| --- | --- |
| `target_id`、`target_from`、`client_name` | 场景 ID、平台来源与客户端名称 |
| `sender_id`、`sender_from`、`sender_name` | 发送者信息（主动推送会话中可能为空） |
| `message_id`、`reply_id`、`messages`、`session_id`、`timestamp` | 触发消息、引用目标、原始消息链、会话 UUID 与时间戳 |
| `prefixes`、`muted`、`custom_admins`、`enabled_modules` | 命令前缀、禁止发言状态、自定义管理员 Union ID 与已启用模块 |
| `locale`、`tz`、`display_tz`、`tz_label`、`display_tz_label` | `Locale` 对象（语言代码为 `locale.locale`）、场景时区与展示时区及其偏移文本 |
| `timezone_offset`、`display_timezone_offset`、`tmp` | 场景与个人显示时区偏移（`timedelta`，未设置时为 `None`）与临时字典 |
| `bot_name`、`bot_id`、`is_private`、`fetch`、`support_*` | 本地化机器人名称、账号 ID、私聊与主动会话标识及平台能力标志 |

## 发送消息

| 方法 | 关键参数（默认值） | 说明 |
| --- | --- | --- |
| `send_message()` | `message_chain`、`quote=True`、`disable_secret_check=False`、`callback=None`、`callback_id=None`、`callback_timeout=1800`、`callback_once=False` | 发送消息并返回 `FinishedSession` |
| `finish()` | 参数同 `send_message()`，`message_chain` 可省略 | 发送后抛出 `SessionFinished`，未传入消息链时仅结束会话 |
| `send_direct_message()` | `message_chain`、`disable_secret_check=False` | 提交后立即返回 `None` |
| `send_private_message()` | `message_chain`、`user_id=None`、`disable_secret_check=False` | 私聊发送，返回消息 ID 列表（空列表表示失败） |

```python
from akaribot.core.api import Bot, I18NContext, Image, Plain


async def show(msg: Bot.MessageSession):
    sent = await msg.send_message([Plain("你好，"), Image("https://example.com/avatar.png")])
    if sent.message_id:
        await sent.delete()
    await msg.finish(I18NContext("demo.done"))
```

说明：

- `FinishedSession.message_id` 记录已发送的消息 ID 列表（平台未返回时为空列表），调用 `await sent.delete()` 可撤回该消息。
- `callback` 在用户引用回复或点击交互按钮时触发，输入参数为响应的 `MessageSession`。`callback_timeout` 默认 1800 秒（传入 `None` 时不限制有效时间），`callback_once=True` 表示仅触发一次。
- 省略 `callback_id` 时，框架会为无 `reply_id` 的按钮生成虚拟 ID。消息无按钮时按实际消息 ID 绑定。

<NoticeBox type="warning">

发送路径默认执行 `MessageChain.is_safe` 的敏感信息扫描。检查未通过时，整条消息链将被替换为 `error.message.chain.unsafe`。

仅当确认内容安全时，才允许传入 `disable_secret_check=True` 跳过检查。

</NoticeBox>

## 等待用户输入

| 方法 | 关键参数（默认值） | 说明 |
| --- | --- | --- |
| `wait_confirm()` | `message_chain=None`、`quote=True`、`delete=True`、`timeout=120`、`append_instruction=True`、`no_confirm_action=True`、`release_execution_lock=True`、`consume_any_message=False`、`confirm_token=None` | 等待确认，返回 `bool` |
| `wait_next_message()` | `message_chain=None`、`quote=True`、`delete=False`、`timeout=120`、`append_instruction=True` | 等待同一发送者的下一条消息，返回 `MessageSession` |
| `wait_reply()` | `message_chain`、`quote=True`、`delete=False`、`timeout=120`、`all_=False`、`append_instruction=True` | 等待引用该消息的回复，返回 `MessageSession` |
| `wait_anyone()` | `message_chain=None`、`quote=False`、`delete=False`、`timeout=120` | 等待场景内任意成员回复，返回 `MessageSession` |

```python
from akaribot.core.api import Bot, WaitCancelException


async def choose(msg: Bot.MessageSession):
    try:
        if not await msg.wait_confirm("确认继续吗？", timeout=60):
            await msg.finish("已取消")
    except WaitCancelException:
        await msg.finish("等待超时")
```

说明：

- **超时与锁**：默认超时 120 秒（传入 `None` 时不限制等待时间），等待期间释放执行锁并在返回前重新获取。超时、取消或重新获取锁失败时抛出 `WaitCancelException`。
- **确认模式（`wait_confirm`）**：传入 `confirm_token` 时要求原样回复口令，否则接受常规确认词（发送 `no` 返回 `False`）。若启用全局 `no_confirm` 则直接返回 `no_confirm_action`，设置 `consume_any_message=True` 时任意消息都会结束等待。
- **引用回复回退（`wait_reply`）**：平台不支持引用回复时，自动转为 `wait_next_message()`（`all_=True` 时转为 `wait_anyone()`），并以 `quote=False` 发送提示。
- **匹配消息的处理方式**：`wait_confirm()` 与 `wait_reply()` 会直接取走匹配消息。`wait_next_message()` 与 `wait_anyone()` 命中的消息仍会经过常规解析器，命令消息不会结束等待。

<NoticeBox type="warning">

`WaitCancelException` 与 `SessionFinished` 均继承自 `BaseException`，无法通过 `except Exception` 捕获。

</NoticeBox>

## 权限与常用会话操作

### 权限检查

| 方法 | 类型 | 说明 |
| --- | --- | --- |
| `check_super_user()` | 同步 | 发送者是否为超级用户 |
| `check_permission()` | 异步 | 自定义管理员或超级用户返回 `True`，否则查询平台原生管理员权限 |
| `check_native_permission(user_id=None)` | 异步 | 查询指定成员或发送者的平台原生管理员权限 |

```python
from akaribot.core.api import Bot


async def manage(msg: Bot.MessageSession):
    if not msg.check_super_user() and not await msg.check_permission():
        await msg.finish("权限不足")
```

### 其他会话操作

| 方法 | 关键参数（默认值） | 说明 |
| --- | --- | --- |
| `as_display()` | `text_only=False`、`element_filter=None`、`connector="\n"` | 将触发消息转换为文本，`text_only=True` 仅保留纯文本（主动会话调用前需要检查 `messages` 是否为空） |
| `delete()` | `reason=None` | 删除触发消息 |
| `sleep()` / `hold()` / `release()` / `start_typing()` / `end_typing()` | `s` / 无 | 暂停并释放执行锁 / 保持或释放平台上下文 / 切换输入状态 |
| `format_time()` / `format_num()` | `timestamp`、`date=True`、`simple=False`、`time=True`、`seconds=True`、`timezone=True` / `number`、`precision=0` | 按会话时区与语言格式化时间或格式化数值 |
| `now()` / `today()` | 无 | 按场景时区返回当前时间与日期 |
| `restrict_member()` / `unrestrict_member()` | `user_id`、`duration=None`、`reason=None`、`wait=False` | 禁止成员发言（`duration=None` 为永久）或解除禁止发言 |
| `kick_member()` / `ban_member()` / `unban_member()` | `user_id`、`reason=None`（`unban` 无 `reason`） | 移除、封禁或解除封禁成员 |
| `add_reaction()` / `remove_reaction()` | 表情参数 | 对触发消息添加或移除回应表情 |
| `grant_permission_group()` / `revoke_permission_group()` | 成员与权限组参数 | 管理平台权限组 |
| `call_onebot_api()` / `handle_error_signal()` | `api_name`、`**kwargs` / 错误信号参数 | 调用 OneBot 扩展接口（不支持时返回 `{"success": False, "error": ...}`，`call_api()` 已弃用）或提交错误信号 |

## 消息链与消息元素

### 消息链

`MessageChain` 用于组合与操作消息元素，常用方法如下：

| 方法或运算 | 参数 | 说明 |
| --- | --- | --- |
| `MessageChain.assign(elements)` | 字符串、元素、列表或消息链 | 构造消息链，传入已有消息链时原样返回，需要独立副本时请调用 `copy()` |
| `append()` / `insert()` / `remove()` | 元素或纯字符串（`insert` 需要 `index`） | 追加、插入（字符串自动转换为 `PlainElement`）或删除元素 |
| `extend()` / `copy()` | 另一条消息链或元素列表 / 无 | 原地拼接或复制 |
| `contains()` / `only()` / `in` | 元素类型或类型元组 | 检查包含或唯一类型（`in` 仅接受元素类型，传入实例抛出 `TypeError`） |
| `+` / `+=` | `MessageChain`、元素列表或单个元素 | 返回深拷贝的新消息链或原地追加（不支持纯字符串） |
| `to_str(text_only=True)` | `text_only`、`element_filter`、`connector` | 序列化为文本（默认 `text_only=True`，而 `as_display()` 默认 `False`） |

```python
from akaribot.core.api import Image, MessageChain, Plain

chain = MessageChain.assign([Plain("标题"), Image("https://example.com/cover.png")])
chain += Plain("\n结尾")
text = chain.to_str(text_only=True)
```

多平台与多语言消息链会在发送阶段自动匹配：

- `PlatformMessageChain.assign(mapping)`：按 `session_info.target_from` 匹配，未匹配时回退至 `default`。
- `I18NMessageChain.assign(mapping)`：按 `session_info.locale.locale` 匹配，必须包含 `default` 项，否则抛出 `ValueError`。

### 消息元素

| 构造器 | 关键参数（默认值） | 说明 |
| --- | --- | --- |
| `Plain()` / `Markdown()` | `*texts`、`disable_joke=False`、`allow_parse=True` | 纯文本与 Markdown，`allow_parse=False` 跳过 KE 码与多语言标记解析 |
| `Image()` / `Audio()` / `Video()` | `path`、`headers=None`、`max_h=None`、`allow_split=True` / `path` | 图片（路径、URL、Base64 或 PIL 对象）、音频与视频 |
| `Embed()` / `EmbedField()` | `title`、`description`、`url`、`timestamp`、`color=0x0091FF`、`image`、`thumbnail`、`author`、`footer`、`fields` / `name`、`value`、`inline=False` | 富文本卡片与字段 |
| `I18NContext()` | `key`、`fallback=True`、`locale_failed_prompt=True`、`disable_joke=False`、`**kwargs` | 按会话语言解析的本地化文案 |
| `Mention()` | `user_id` | 提及用户（格式为平台前缀加用户 ID） |
| `Url()` | `url`、`trusted=None`、`md_format=False`、`md_format_name=None` | 受 URL 审计策略控制的链接 |
| `FormattedTime()` | `timestamp`、`date=True`、`simple=False`、`time=True`、`seconds=True`、`timezone=True` | 按会话时区格式化的时间元素 |
| `ActionText()` | `text`、`show=None`、`reference=False`、`show_on_fallback=True`、`quote_on_fallback=False` | 可点击插入输入框的命令文本 |
| `Button()` / `ButtonFrame()` | `show`、`value`、`reply_id=None`、`permission=OWNER`、`click_limit=1` / `rows` | 交互按钮与按钮行布局 |

<NoticeBox type="warning">

`Plain`、`Image`、`Embed` 等名称绑定的是对应元素的 `assign` 类方法。

判断元素类型时请使用 `PlainElement`、`ImageElement`、`EmbedElement` 等真实类。

</NoticeBox>

### 消息节点与自动回退

`MessageNodes.assign(values, name=None)` 将多条 `MessageChain` 组合为转发消息节点，支持直接传入 `send_message()`：

```python
from akaribot.core.api import MessageChain, MessageNodes, Plain

nodes = MessageNodes.assign([
    MessageChain.assign([Plain("第一条")]),
    MessageChain.assign([Plain("第二条")]),
])
await msg.send_message(nodes)
```

发送阶段框架会按目标平台能力自动回退：

| 元素 | 所需平台能力 | 不支持时的回退行为 |
| --- | --- | --- |
| `Markdown` | `support_markdown` | 转换为纯文本 |
| `Embed` | `support_embed` | 转换为图文混排 |
| `ActionText` | `support_action_text` | 转换为纯文本 |
| `Button` / `ButtonFrame` | `support_button` | 过滤移除 |
| `MessageNodes` | `support_handle_message_nodes` | 合成渲染为图片 |

此外，空消息链会替换为 `error.message.chain.empty`，未通过 `is_safe` 检查的整条消息链会替换为 `error.message.chain.unsafe`。

## 相关文档

- 模块注册与命令模板说明，参见[模块开发](module-development.md)。
- 纯文本嵌入 KE 码、I18N 标记与 AT 码的用法，参见[占位符](placeholders.md)。
- 本地化键名与插值规则，参见[本地化](i18n.md)。
- 核心全部公开导出清单，参见[公开 API](public-api.md)。
