# 模块开发

本指南以一个名为 `greet` 的示例模块贯穿全文，带你从零生成最小模块，并逐步为其叠加参数解析、多轮交互、正则响应、定时推送、Hook、平台事件与持久化能力。

阅读前建议具备 Python 异步编程基础，并已通过[核心运行时](index.md)了解整体结构。

按当前阶段选择阅读起点：

- **首次编写模块**：按“第一步”至“第三步”顺序实操，先跑通 `greet` 并体验参数与多轮对话。
- **已熟悉基础流程**：可直接跳转至正则、定时任务、Hook 与包清单章节按需查阅。

## 第一步：创建并跑通最小模块 `greet`

### 准备工作

打开终端进入实例目录，启动终端界面：

```bash
akaribot tui
```

点击侧边栏的“开发”（或按 `Ctrl+←` / `Ctrl+→` 切换页面），查看当前实例与已安装包清单，按 `n` 打开“新建包”对话框：

![开发页：上方为实例与工作区信息，中间为已安装包的清单，底部为操作按钮与所选包的详情](assets/tui-dev-packages.png)

### 生成模块脚手架

![新建包对话框：名称、类型与目标目录，下方为生成选项](assets/tui-dev-new-package.png)

按以下内容填写对话框：

| 字段 | 本次填写 | 说明 |
| --- | --- | --- |
| 名称 | `greet` | 模块名，建议使用小写字母、数字和下划线，不可含空格或斜杠 |
| 类型 | 模块 | 保持默认值“模块” |
| 目标目录 | `akari-modules` | 相对工作区根目录（未配置时相对实例根目录），生成 `akari-bot-module-greet/` |
| 生成配置 | 不勾选 | 后续按需补充 `config.py` |
| 生成数据库 | 不勾选 | 后续按需补充 `database/` |
| 生成测试 | 勾选 | 保留一条默认集成测试 |

按 `Tab` 切换输入项，按 `Space` 切换复选框，按 `Enter` 提交（`Esc` 放弃）。生成完成后按 `o` 可查看完整日志。

生成的目录结构如下：

```text
akari-modules/akari-bot-module-greet/
  .github/workflows/publish.yml
  README.md
  akaribot/modules/greet/__init__.py
  akaribot/modules/greet/locales/zh_cn.json
  akaribot/modules/greet/manifest.toml
  pyproject.toml
  tests/test_greet.py
```

| 文件 | 用途 |
| --- | --- |
| `pyproject.toml` | 包名、依赖与 `akaribot.modules` 入口点 |
| `manifest.toml` | 包清单，声明语言目录与提供的模块名 |
| `akaribot/modules/greet/__init__.py` | 模块声明与默认命令实现 |
| `locales/zh_cn.json` | 帮助文本与回复文案 |
| `tests/test_greet.py` | 核对默认命令回复的集成测试 |
| `README.md` | 包的安装、命令与结构说明 |
| `.github/workflows/publish.yml` | 推送版本标签后发布至 PyPI 的工作流 |

### 初始代码与第一条回复

`akaribot/modules/greet/__init__.py` 的初始内容如下：

```python
"""greet 模块。"""

from akaribot.core.api import (
    Bot,
    I18NContext,
    module,
)

greet = module(
    "greet",
    desc="{I18N:greet.help.desc}",
    doc=True,
)


@greet.command()
async def _(msg: Bot.MessageSession):
    await msg.finish(I18NContext("greet.message.hello"))
```

- `module()` 声明模块名与帮助简介。
- `@greet.command()` 不传模板时注册默认命令，调用形式为 `~greet`。
- `msg.finish()` 发送 `I18NContext` 渲染的本地化文案并结束当前会话。

打开 `locales/zh_cn.json`，将默认问候语改为中文：

```json
{
    "greet.help": "执行 greet 的默认命令。",
    "greet.help.desc": "greet 模块。",
    "greet.message.hello": "你好，世界！"
}
```

若生成时勾选了测试，同步更新 `tests/test_greet.py` 中的断言文案：

```python
@func_case
async def test_greet_default(tester: Tester):
    """default 命令返回预期文案。"""
    await tester.integrate(
        "~greet",
        Contains("你好，世界！"),
        "greet 的 default 命令应返回预期文案",
    )
    return tester
```

### 安装、启用与首次对话

在 TUI 中切换到侧边栏“模块”页面：

![模块页：搜索 greet 后，右侧显示发行包、安装状态与装载状态](assets/tui-modules-greet.png)

1. 按 `i` 打开安装对话框，输入输出区显示的包绝对路径。
2. 选择“下一步”并选用“可编辑安装本地目录”。可编辑安装直接引用源码，后续改代码无需重复安装。
3. 实例运行时模块会自动加载，未运行时在下次启动时加载。
4. 在聊天中由场景管理员发送 `~module enable greet` 启用模块。修改源码后可重启实例，或由超级用户执行 `~module reload greet` 立即重载。

启用后在聊天中测试效果：

<ChatExample
  :log="[
    '用户：~module enable greet',
    '机器人：成功：开启模块“greet”。',
    '用户：~greet',
    '机器人：你好，世界！',
  ]"
/>

若发送 `~greet` 后无响应，按顺序排查：

- **确认已安装**：在 TUI“模块”页按 `/` 搜索 `greet`，核对安装与装载状态。
- **确认已启用**：在会话中发送 `~module list` 查看当前场景是否已开启。
- **确认已重载**：修改代码或文案后执行 `~module reload greet` 或重启实例。

## 第二步：为 `greet` 添加别名、参数与选项

现在把 `greet` 升级为可指定问候对象与语气的命令。首先在 `module()` 中增加别名 `hi`：

```python
from akaribot.core.api import Bot, I18NContext, module

greet = module(
    "greet",
    alias=["hi"],
    desc="{I18N:greet.help.desc}",
    doc=True,
)
```

再使用 `@greet.command()` 注册带位置参数与可选标志的命令模板：

```python
@greet.command("<name> [--loud] {{I18N:greet.help.target}}")
async def _(msg: Bot.MessageSession, name: str, loud: bool = False):
    key = "greet.message.hello_loud" if loud else "greet.message.hello_target"
    await msg.finish(I18NContext(key, name=name))
```

在聊天中可以这样触发（也支持直接用别名 `~hi`）：

<ChatExample
  :log="[
    '用户：~greet 小可',
    '机器人：你好，小可！',
    '用户：~hi 小可 --loud',
    '机器人：你好，小可！！！欢迎来到这里！',
  ]"
/>

### 模板语法与参数规则

- `<name>`：位置参数，映射到同名函数参数，未传入时取默认值或 `None`。
- `[flag]`：标志选项，标注为 `bool` 时解析为布尔值。
- `[-b]`、`[--foo <bar>]`：连字符选项，`-l` 与 `--l` 等价，选项名中的下划线自动按连字符匹配。仅含单个子参数时可直接以子参数名接收，无法作为标识符的元素使用 `Param` 标注。
- `{{I18N:key}}`：置于模板末尾的帮助文案键，不参与参数解析。
- `int`、`float`、`bool` 按函数类型标注自动转换，失败时抛出 `InvalidCommandFormatError`。
- 单个命令可注册多个模板，用 `priority` 控制匹配优先级（数值越大越优先）。标注为 `Bot.MessageSession` 的参数由框架自动注入，解析结果同时保存在 `msg.parsed_msg`。
- 非基础模块默认需在场景启用后才可调用。若需未启用时也能触发，可声明 `available_without_enable=True`：

```python
@greet.command("verify <token> {{I18N:greet.help.verify}}", available_without_enable=True)
async def _(msg: Bot.MessageSession, token: str):
    ...
```

### `module()` 常用参数速查

| 参数 | 说明 |
| --- | --- |
| `module_name` | 命令首词，同时作为模块唯一标识 |
| `alias` | 别名，支持字符串、列表或 `{别名: 完整命令}` 映射 |
| `desc` / `doc` / `hidden` | 帮助简介、在线文档开关与隐藏标记 |
| `recommend_modules` / `base` / `load` | 推荐模块、强制启用（基础模块）与加载开关 |
| `rss` / `regex` / `event` | 声明依赖的平台能力，影响场景是否允许启用 |
| `required_admin` / `required_superuser` / `required_base_superuser` | 模块级权限门槛 |
| `required_bot_permissions` | 启用前要求机器人具备的平台权限 |
| `suppress_invalid_prompt` / `available_for` / `exclude_from` | 提示开关与适用平台范围 |

## 第三步：给 `greet` 加入多轮对话交互

当一条命令需要向用户追问确认或补充信息时，使用 `MessageSession` 的等待方法：

| 方法 | 适用场景 | 返回值 |
| --- | --- | --- |
| `wait_confirm()` | 确认是或否 | `bool` |
| `wait_next_message()` | 收集同一用户的下一条消息 | `MessageSession` |
| `wait_reply()` | 要求用户引用提示消息回复 | `MessageSession` |
| `wait_anyone()` | 收集场景内任意成员的回复 | `MessageSession` |

等待方法默认超时 120 秒，等待期间释放执行锁并在返回前重新获取。超时、取消或重新获取锁失败时抛出 `WaitCancelException`。仅需定时暂停时调用 `await msg.sleep(3)`。

```python
from akaribot.core.api import Bot, I18NContext, WaitCancelException
```

### 等待确认（`~greet reset`）

清空用户的自定义问候语前，先通过 `wait_confirm()` 确认。不可逆操作可传入 `confirm_token` 要求原样回复口令：

```python
@greet.command("reset {{I18N:greet.help.reset}}")
async def _(msg: Bot.MessageSession):
    try:
        confirmed = await msg.wait_confirm(
            I18NContext("greet.message.reset.confirm"),
            timeout=60,
        )
    except WaitCancelException:
        await msg.finish(I18NContext("greet.message.timeout"))
        return
    if not confirmed:
        await msg.finish(I18NContext("greet.message.cancelled"))
        return
    await msg.finish(I18NContext("greet.message.reset.done"))
```

<ChatExample
  :log="[
    '用户：~greet reset',
    '机器人：确定要重置你的自定义问候语吗？（回复“是”确认，回复“否”取消）',
    '用户：是',
    '机器人：已重置为默认问候语。',
  ]"
/>

### 收集下一条消息（`~greet rename`）

让用户在下一条消息中输入想要使用的称呼。等待期间用户发送的其他命令仍会正常执行，等待会保持挂起直至收到非命令消息或超时：

```python
@greet.command("rename {{I18N:greet.help.rename}}")
async def _(msg: Bot.MessageSession):
    try:
        reply = await msg.wait_next_message(
            I18NContext("greet.message.rename.prompt"),
            delete=True,
            timeout=60,
        )
    except WaitCancelException:
        await msg.finish(I18NContext("greet.message.timeout"))
        return
    name = reply.as_display(text_only=True).strip()
    if not name:
        await msg.finish(I18NContext("greet.message.rename.empty"))
        return
    await msg.finish(I18NContext("greet.message.rename.done", name=name))
```

<ChatExample
  :log="[
    '用户：~greet rename',
    '机器人：请直接发送你希望机器人使用的称呼（60 秒内有效）。',
    '用户：星尘',
    '机器人：好的，之后我会称呼你为“星尘”！',
  ]"
/>

### 引用回复与任意成员抢答（`~greet apply` / `~greet quiz`）

`wait_reply()` 要求用户引用机器人的提示消息回复（平台不支持引用回复时自动转为等待下一条消息，传入 `all_=True` 允许任意成员回复）：

```python
@greet.command("apply {{I18N:greet.help.apply}}")
async def _(msg: Bot.MessageSession):
    try:
        reply = await msg.wait_reply(
            I18NContext("greet.message.apply.prompt"),
            timeout=120,
        )
    except WaitCancelException:
        await msg.finish(I18NContext("greet.message.timeout"))
        return
    note = reply.as_display(text_only=True).strip()
    await msg.finish(I18NContext("greet.message.apply.done", note=note))
```

如果需要让群内任意成员都能参与抢答或接龙，使用 `wait_anyone()`：

```python
@greet.command("quiz {{I18N:greet.help.quiz}}")
async def _(msg: Bot.MessageSession):
    try:
        reply = await msg.wait_anyone(
            I18NContext("greet.message.quiz.prompt"),
            timeout=30,
        )
    except WaitCancelException:
        await msg.finish(I18NContext("greet.message.quiz.timeout"))
        return
    answer = reply.as_display(text_only=True).strip()
    await msg.finish(I18NContext("greet.message.quiz.result", answer=answer))
```

<ChatExample
  :log="[
    '用户：~greet quiz',
    '机器人：抢答开始！30 秒内任意成员发送任意问候词即可接龙。',
    '用户：早安！',
    '机器人：收到接龙内容：“早安！”，本轮抢答结束！',
  ]"
/>

<NoticeBox type="warning" title="等待异常">

`WaitCancelException` 与 `SessionFinished` 继承自 `BaseException`，普通的 `except Exception` 无法捕获。

等待超时、用户取消与会话结束需要分别捕获处理。

</NoticeBox>

## 第四步：让 `greet` 自动响应消息与定时推送

### 正则匹配（`@greet.regex`）

无需命令前缀、直接按文本模式触发时，使用 `@greet.regex()`（记得在 `module()` 中声明 `regex=True`）：

```python
import re

from akaribot.core.api import Bot, I18NContext, PlainElement


# mode="M" 从开头匹配，msg.matched_msg 为 Match 对象
@greet.regex(r"签到\s*(\d+)", mode="M", element_filter=(PlainElement,))
async def _(msg: Bot.MessageSession):
    count = int(msg.matched_msg.group(1))
    await msg.finish(I18NContext("greet.message.sign", count=count))


# mode="A" 全文查找全部匹配并去重，msg.matched_msg 为匹配元组
@greet.regex(
    r"#([A-Za-z0-9_\u4e00-\u9fff]+)",
    flags=re.I,
    mode="A",
    desc="{I18N:greet.help.regex.tag}",
    element_filter=(PlainElement,),
)
async def _(msg: Bot.MessageSession):
    tags = "、".join(msg.matched_msg[:5])
    await msg.send_message(I18NContext("greet.message.tags", tags=tags))
```

<ChatExample
  :log="[
    '用户：签到 7',
    '机器人：已记录第 7 次问候签到！',
    '用户：今天打卡 #早起 #学习',
    '机器人：已为你记录话题标签：早起、学习',
  ]"
/>

常用选项包括：`element_filter=(PlainElement,)` 仅匹配纯文本、`trigger_once_startup=True` 每场景启动后仅触发一次、`skip_long_message_confirm=True` 跳过超长消息确认。正则回调在每条消息到达时均可能被检查，逻辑应保持轻量。

### 定时任务（`@greet.schedule`）

后台定时任务没有会话上下文，需要主动向已启用 `greet` 的场景推送消息时调用 `Bot.post_message()`：

```python
from akaribot.core.api import Bot, CronTrigger, I18NContext, IntervalTrigger


@greet.schedule(CronTrigger.from_crontab("0 4 * * *"))
async def clean_cache():
    for path in greet.cache_path("tmp").glob("*.tmp"):
        path.unlink(missing_ok=True)


@greet.schedule(IntervalTrigger(minutes=30))
async def refresh():
    ...


@greet.schedule(CronTrigger.from_crontab("0 9 * * MON"))
async def weekly_report():
    await Bot.post_message("greet", I18NContext("greet.message.weekly"))
```

周一上午 9 点，所有启用了 `greet` 模块的场景会自动收到主动推送：

<ChatExample
  :log="[
    '〰〰〰 周一 09:00 〰〰〰',
    '机器人：新的一周开始啦，早安各位！发送 `~greet` 开始今天的问候吧。',
  ]"
/>

支持 `CronTrigger`、`IntervalTrigger`、`DateTrigger` 以及 `AndTrigger`、`OrTrigger` 组合触发器，同一函数可叠加多个 `@schedule`。`IntervalTrigger` 受 `schedule_interval_multiplier` 缩放影响，便于测试时缩短周期。

## 第五步：挂载 Hook 与订阅平台事件

### 常用 Hook 场景

Hook 挂载在消息处理链的固定阶段，用于统计、出站拦截或统一异常处理，而不替代命令：

```python
from akaribot.core.api import Bot, HookPoint, I18NContext, Logger


# 1. 命令执行完成后记录日志
@greet.hook(point=HookPoint.EXECUTION_FINISHED, priority=50, name="count")
async def _(ctx: Bot.ParserHookContext):
    if ctx.module_name != "greet":
        return
    Logger.info(f"greet 执行完成: {ctx.command_first_word}")


# 2. 拦截出站消息（返回 ctx.Stop() 取消发送，或改写 ctx.outgoing.chain）
@greet.hook(point=HookPoint.OUTGOING_BEFORE_SEND, priority=10, name="mute_guard")
async def _(ctx: Bot.ParserHookContext):
    if ctx.session_info.fetch and ctx.session_info.muted:
        return ctx.Stop()


# 3. 统一兜底已知异常（返回 ctx.Handled() 阻止默认错误日志）
@greet.hook(point=HookPoint.EXECUTION_ERROR, priority=90, name="friendly_error", timeout=0)
async def _(ctx: Bot.ParserHookContext):
    if ctx.module_name != "greet":
        return
    error = ctx.data.get("error")
    if not isinstance(error, Exception):
        return
    Logger.error(f"greet 执行失败: {error!r}")
    await ctx.msg.send_message(I18NContext("greet.message.error"))
    return ctx.Handled()
```

- `priority` 越小越先执行（默认 `100`），`timeout` 默认 5 秒（小于或等于 0 表示不限时）。
- `server_scope=True` 的 Hook 不受场景模块开关限制，仍受全局停用与平台范围限制。
- 带名称的 Hook 按 `模块名.钩子名` 注册。`Bot.Hook.trigger("greet.count")` 仅调用该模块回调，名称不含点号时广播至全部同名 Hook。

### 订阅平台事件（`@greet.event`）

`@greet.event()` 订阅适配器上报的平台事件（不经过命令解析），例如新成员入群时记录日志或发送欢迎语（需在 `module()` 中声明 `event=True`）：

```python
from akaribot.core.api import Bot, Logger


@greet.event("member_joined", available_for="QQBot|Group")
async def _(event: Bot.EventInfo):
    Logger.info(f"新成员加入: {event.target_id}, {event.sender_id}")
```

将事件目标转换为会话对象并发送欢迎消息后，群聊中的效果如下：

<ChatExample
  :log="[
    '〰〰〰 新成员加入了群聊 〰〰〰',
    '机器人：欢迎新朋友加入！发送 `~greet` 可以打个招呼哦。',
  ]"
/>

### `HookPoint` 阶段速查

- **会话与消息**：`SESSION_READY`、`SESSION_BEFORE_WAIT`、`MESSAGE_NORMALIZED`。
- **命令处理**：`COMMAND_PREPARE`、`COMMAND_BEFORE_PARSE`、`COMMAND_BEFORE_EXECUTE`、`COMMAND_ROUTE`、`COMMAND_UNMATCHED`。
- **正则匹配**：`REGEX_ROUTE`、`REGEX_CANDIDATE`、`CHANNEL_CLAIM`、`REGEX_PREPARE`、`REGEX_BEFORE_EXECUTE`。
- **执行结果**：`EXECUTION_FINISHED`、`EXECUTION_ERROR`、`FINISHED`。
- **出站发送**：`OUTGOING_BEFORE_SEND`、`OUTGOING_SENT`、`OUTGOING_FAILED`。

## 第六步：完善包结构、配置、持久化与运行时工具

### 完整包结构与清单

当 `greet` 演进为包含配置表与数据库的完整模块时，典型目录结构如下：

```text
akari-bot-module-greet/
  pyproject.toml
  akaribot/modules/greet/
    __init__.py         module() 声明与命令/任务/Hook
    config.py           @on_module_config 配置模板（可选）
    database/models.py  DBModel 数据模型（可选）
    locales/zh_cn.json  文案与配置注释
    manifest.toml       包元数据清单
```

`pyproject.toml` 声明依赖与入口点，`manifest.toml` 声明包元数据（实际版本范围以包根目录 `pyproject.toml` 为准）：

```toml
# pyproject.toml
dependencies = ["akari-bot-core"]

[project.entry-points."akaribot.modules"]
greet = "akaribot.modules.greet"

# manifest.toml
schema = 1
requires_core_api = ">=1,<2"
config_table = "module_greet"
provides_modules = ["greet"]
```

`manifest.toml` 常用字段如下：

| 字段 | 说明 |
| --- | --- |
| `schema` | 清单结构版本，当前为 `1` |
| `requires_core_api` | 核心 API 兼容区间，默认 `>=1,<2` |
| `locales` | 语言文件目录，默认 `locales`，相对导入包目录解析 |
| `assets` | 只读静态资源目录，未设置时取导入包根目录 |
| `migrations`、`config_migrations` | 数据库迁移与配置迁移目录 |
| `config_table`、`config_schema_version` | 配置表名与新配置初始结构版本（默认 `1`） |
| `provides_modules` | 该包提供的模块名称列表 |
| `owned_tables` | 数据清理时归属本包的数据表列表 |
| `credential_fields` | 启动前用于多实例查重的登录信息字段 |

`PackageRegistry` 按已安装包声明的入口与依赖关系决定加载顺序，模块仅依赖 `akaribot.core.api`。装卸与重载在 JobQueue 处理完存量任务且 Scheduler 进入维护状态后执行，失败详情记入 `.cache_loader`。

### 权限、配置、数据库与本地化

- **权限**：通过 `module()` 或 `@command()` 的 `required_admin`、`required_superuser`、`required_base_superuser` 与 `required_bot_permissions` 声明。运行时可用 `await msg.check_permission()` 或 `msg.check_super_user()` 动态判断。参见[权限](permissions.md)。
- **配置**：在 `config.py` 中用 `@on_module_config("greet")` 声明配置表 `module_greet`，并在 `locales/zh_cn.json` 中以 `config.comments.module_greet.<字段名>` 补充注释。参见[配置](config.md)。
- **数据库**：在 `database/models.py` 中继承 `DBModel` 并在 `Meta.table` 声明表名，同步登记至 `manifest.toml` 的 `owned_tables`，结构变更通过 `migrations/` 管理。参见[数据库](database.md)。
- **本地化**：所有用户可见文案使用 `I18NContext("key", **参数)`，仅编辑 `locales/zh_cn.json`。参见[本地化](i18n.md)。

### 常用业务工具与托管资源

- **业务工具**：
  - `CoolDown(key, msg, delay, whole_target=False)`：按用户或场景记录冷却，`check()` 返回剩余秒数。
  - `gained_petal()`、`lost_petal()`、`cost_petal()`、`sign_get_petal()`、`reset_petals_if_due()`：查询或变更花瓣余额并提示。
  - `PlayState(game, msg)`：按会话保存小游戏状态（默认 3600 秒过期）。`running()` 标记运行状态，`disable()` 取消挂起等待。`_status`、`_generation`、`_session` 为保留键，不得通过 `update()` 覆盖。
- **框架托管资源（`Bind.Module`）**：
  - `state()`：跨重载保留进程内状态。
  - `cache()`：随版本变化自动失效的缓存。
  - `resource()`：首次访问时加载，关闭时释放。
  - `cache_path()`：获取框架管理的缓存目录。
  - `cleanup()`：注册退出清理回调。
  - `spawn()`：创建由框架跟踪的后台任务。

同一用户已有命令在执行时，框架会拒绝其新发起的命令并提示稍后再试。

## 相关文档

- 查阅发送、等待、消息链与消息元素的完整参数参见[消息 API](message-api.md)。
- 查阅 `akaribot.core.api` 全部公开符号参见[公开 API](public-api.md)。
- 了解模块在 Server 内的加载与执行链路参见[架构](architecture.md)。
