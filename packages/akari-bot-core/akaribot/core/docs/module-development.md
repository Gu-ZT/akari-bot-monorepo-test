# 模块开发

本文以示例模块 `greet` 为例，介绍模块的创建、参数解析、多轮交互、正则匹配、定时任务、Hook、平台事件以及数据持久化的实现方法。

阅读前建议具备 Python 异步编程基础，并已通过[核心运行时](index.md)了解整体结构。

按当前阶段选择阅读起点：

- **首次编写模块**：请按“第一步”至“第三步”依次操作，完成最小模块 `greet` 的创建、运行、参数解析与多轮对话。
- **已熟悉基础流程**：可直接跳转至正则、定时任务、Hook 与包清单章节按需查阅。

## 第一步：创建并运行最小模块 `greet`

### 准备工作

打开终端进入实例目录，运行以下命令启动终端界面：

```bash
akaribot tui
```

点击侧边栏的“开发”（或按 `Ctrl+←` / `Ctrl+→` 键切换页面），查看当前实例与已安装包清单，按 `n` 键打开“新建包”对话框。

![开发页：上方为实例与工作区信息，中间为已安装包的清单，底部为操作按钮与所选包的详情](assets/tui-dev-packages.png)

### 生成模块脚手架

![新建包对话框：名称、类型与目标目录，下方为生成选项](assets/tui-dev-new-package.png)

按以下内容填写对话框：

| 字段 | 本次填写 | 说明 |
| --- | --- | --- |
| 名称 | `greet` | 模块名称，建议使用小写字母、数字和下划线，禁止包含空格或斜杠 |
| 类型 | 模块 | 保持默认值“模块” |
| 目标目录 | `akari-modules` | 相对工作区根目录（未配置时相对实例根目录），生成 `akari-bot-module-greet/` |
| 生成配置 | 未勾选 | 后续按需补充 `config.py` |
| 生成数据库 | 未勾选 | 后续按需补充 `database/` |
| 生成测试 | 勾选 | 保留一条默认集成测试 |

按 `Tab` 键切换输入项，按 `Space` 键切换复选框，按 `Enter` 键提交（按 `Esc` 键取消）。生成完成后按 `o` 键可查看完整日志。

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

各文件用途如下：

| 文件 | 用途 |
| --- | --- |
| `pyproject.toml` | 包名、依赖与 `akaribot.modules` 入口点 |
| `manifest.toml` | 包清单，声明语言目录与提供的模块名称 |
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
)


@greet.command()
async def _(msg: Bot.MessageSession):
    await msg.finish(I18NContext("greet.message.hello"))
```

说明：

- `module()` 声明模块名称与帮助简介。
- `@greet.command()` 未传入模板时注册默认命令，调用形式为 <CommandInline command="greet" />。
- `msg.finish()` 发送 `I18NContext` 渲染的本地化文案并结束当前会话。

打开 `locales/zh_cn.json`，将默认问候语修改为中文。

示例：

```json
{
    "greet.help": "执行 greet 的默认命令。",
    "greet.help.desc": "greet 模块。",
    "greet.message.hello": "你好，世界！"
}
```

若生成时勾选了测试，`tests/test_greet.py` 会通过 `HasI18N("greet.message.hello")` 按本地化键名验证回复。调整 `locales/zh_cn.json` 中的文案措辞时无需修改该测试，仅当键名变更时才需要同步更新用例。

示例：

```python
from akaribot.testing import HasI18N, Tester, func_case


@func_case
async def test_greet_default(tester: Tester):
    """default 命令返回预期文案。"""
    await tester.integrate(
        "~greet",
        HasI18N("greet.message.hello"),
        "greet 的 default 命令应返回预期文案",
    )
    return tester
```

### 安装、启用与首次对话

在 TUI 中切换至侧边栏“模块”页面。

![模块页：搜索 greet 后，右侧显示包、安装状态与加载状态](assets/tui-modules-greet.png)

1. 按 `i` 键打开安装对话框，输入输出区显示的包绝对路径。
2. 选择“下一步”并选用“可编辑安装本地目录”。可编辑安装直接引用源码，后续修改代码无需重复安装。
3. 实例运行时模块会自动加载，未运行时在下次启动时加载。
4. 在聊天中由场景管理员发送 <CommandInline command="module enable greet" /> 启用模块。修改源码后可重启实例，或由超级用户执行 <CommandInline command="module reload greet" /> 立即重载。

启用后在聊天中测试效果：

<ChatExample
  :messages="[
    { role: 'user', text: '~module enable greet' },
    { role: 'bot', key: 'core.message.module.enable.success', params: { module: 'greet' } },
    { role: 'user', text: '~greet' },
    { role: 'bot', text: '你好，世界！' },
  ]"
/>

若发送 <CommandInline command="greet" /> 后无响应，请按以下顺序排查：

- **确认已安装**：在 TUI“模块”页按 `/` 键搜索 `greet`，核对安装与加载状态。
- **确认已启用**：在会话中发送 <CommandInline command="module list" /> 查看当前场景是否已启用。
- **确认已重载**：修改代码或文案后执行 <CommandInline command="module reload greet" /> 或重启实例。

## 第二步：为 `greet` 添加别名、参数与选项

本节为 `greet` 模块添加别名，并注册支持指定问候对象与语气的命令。

首先在 `module()` 中增加别名 `hi`：

```python
from akaribot.core.api import Bot, I18NContext, module

greet = module(
    "greet",
    alias=["hi"],
    desc="{I18N:greet.help.desc}",
)
```

再使用 `@greet.command()` 注册包含位置参数与可选标志的命令模板：

```python
@greet.command("<name> [--loud] {{I18N:greet.help.target}}")
async def _(msg: Bot.MessageSession, name: str, loud: bool = False):
    key = "greet.message.hello_loud" if loud else "greet.message.hello_target"
    await msg.finish(I18NContext(key, name=name))
```

在聊天中可以按以下方式触发（也支持直接使用别名 <CommandInline command="hi" />）：

<ChatExample
  :log="[
    '用户：~greet 小可',
    '机器人：你好，小可！',
    '用户：~hi 小可 --loud',
    '机器人：你好，小可！！！欢迎来到这里！',
  ]"
/>

### 模板语法与参数规则

- `<name>`：位置参数，映射至同名函数参数，未传入时使用默认值或 `None`。
- `[flag]`：标志选项，标注为 `bool` 时解析为布尔值。
- `[-b]`、`[--foo <bar>]`：以连字符开头的选项，`-l` 与 `--l` 等价，选项名称中的下划线自动按连字符匹配。仅包含单个子参数时可直接以子参数名接收，无法作为标识符的元素使用 `Annotated[类型, Param("<名字>")]` 标注。
- `(a|b)` 与 `[a|b]`：互斥字面量选项，圆括号表示必选，方括号表示可省略。处理函数使用 `Annotated[T, Choice()]` 标注参数类型（例如 `status: Annotated[bool, Choice()]`），解析后自动按类型 `T` 转换。解析器仍兼容旧的 `Choice(T)` 与 `Param("<名字>", 类型)` 标注，新代码使用上述 `Annotated` 写法。
- `{{I18N:key}}`：置于模板末尾的帮助文案键，仅由帮助系统读取。
- `int`、`float`、`bool` 按函数类型标注自动转换，失败时抛出 `InvalidCommandFormatError`。
- 单个命令可注册多个模板，通过 `priority` 控制匹配优先级（数值越大越优先）。标注为 `Bot.MessageSession` 的参数由框架自动注入，解析结果同时保存在 `msg.parsed_msg`。
- 在 `@greet.command()` 中声明 `parallel=True` 时，该命令跳过执行锁，可与同一用户的其他命令并行执行。
- 非基础模块默认需要在场景中启用后才可调用。若需要在未启用时也能触发，可声明 `available_without_enable=True`。

以下示例展示未启用即可触发的命令声明：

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
| `desc` / `hidden` | 帮助简介与隐藏标记 |
| `recommend_modules` / `base` / `load` | 推荐模块、强制启用（基础模块）与加载开关 |
| `rss` / `regex` / `event` | 声明依赖的平台能力，影响场景是否允许启用 |
| `required_admin` / `required_superuser` / `required_base_superuser` | 模块级权限门槛 |
| `required_bot_permissions` | 启用前要求机器人具备的平台权限 |
| `suppress_invalid_prompt` / `available_for` / `exclude_from` | 提示开关与适用平台范围 |

模块是否存在在线文档由框架自动检测，包内存在 `docs/index.md` 时自动生效，无需在 `module()` 中手动声明。

## 第三步：为 `greet` 添加多轮对话交互

当命令需要向用户追问确认或补充信息时，可以使用 `MessageSession` 提供的等待方法：

| 方法 | 适用场景 | 返回值 |
| --- | --- | --- |
| `wait_confirm()` | 确认是或否 | `bool` |
| `wait_next_message()` | 收集同一用户的下一条消息 | `MessageSession` |
| `wait_reply()` | 要求用户引用提示消息回复 | `MessageSession` |
| `wait_anyone()` | 收集场景内任意成员的回复 | `MessageSession` |

等待方法默认超时 120 秒，等待期间释放执行锁并在返回前重新获取。超时、取消或重新获取锁失败时抛出 `WaitCancelException`。仅需定时暂停时调用 `await msg.sleep(3)`。

以下示例均需要先导入对应符号：

```python
from akaribot.core.api import Bot, I18NContext, WaitCancelException
```

### 等待确认（<CommandInline command="greet reset" />）

清空用户的自定义问候语前，先通过 `wait_confirm()` 确认。不可逆操作可传入 `confirm_token`，要求用户原样回复这个口令。

示例：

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

### 收集下一条消息（<CommandInline command="greet rename" />）

调用 `wait_next_message()` 收集用户在下一条消息中输入的称呼。等待期间用户发送的其他命令仍会正常执行，等待状态会持续保持，直至收到非命令消息或超时。

示例：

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

### 引用回复与任意成员抢答（<CommandInline command="greet apply" /> / <CommandInline command="greet quiz" />）

`wait_reply()` 要求用户引用机器人的提示消息回复。平台不支持引用回复时，框架会自动转为等待下一条消息，传入 `all_=True` 可允许任意成员回复。

示例：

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

若允许场景内任意成员参与抢答或接龙，可使用 `wait_anyone()`。

示例：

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

`WaitCancelException` 与 `SessionFinished` 继承自 `BaseException`，`except Exception` 无法捕获。

等待超时、用户取消与会话结束需要分别捕获处理。

</NoticeBox>

## 第四步：为 `greet` 添加自动响应与定时推送

### 正则匹配（`@greet.regex`）

需要直接按文本模式匹配消息并触发时，请使用 `@greet.regex()`，同时在 `module()` 中声明 `regex=True`。

示例：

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

常用选项如下：

- `element_filter=(PlainElement,)`：仅匹配纯文本元素。
- `trigger_once_startup=True`：每个场景在实例启动后仅触发一次。
- `skip_long_message_confirm=True`：跳过超长消息确认。

正则回调在每条消息到达时均可能被检查，处理逻辑应保持简短，避免耗时操作。

### 定时任务（`@greet.schedule`）

后台定时任务没有会话上下文，需要主动向已启用 `greet` 的场景推送消息时，请调用 `Bot.post_message()`。

示例：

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
  :messages="[
    { role: 'user', text: '~module enable greet' },
    { role: 'bot', key: 'core.message.module.enable.success', params: { module: 'greet' } },
    { role: 'divider', text: '周一 09:00' },
    { role: 'bot', text: '新的一周开始啦，早安各位！发送 `~greet` 开始今天的问候吧。' },
  ]"
/>

`@greet.schedule()` 支持 `CronTrigger`、`IntervalTrigger`、`DateTrigger` 以及 `AndTrigger`、`OrTrigger` 组合触发器，同一函数可叠加多个 `@schedule`。

`IntervalTrigger` 按 `schedule_interval_multiplier` 倍数调整触发间隔，便于测试时缩短周期。

## 第五步：挂载 Hook 与订阅平台事件

### 常用 Hook 场景

Hook 挂载在消息处理流程的固定阶段，用于统计、出站拦截或统一异常处理。

示例：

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


# 3. 统一处理已知异常（返回 ctx.Handled() 阻止默认错误日志）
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

说明：

- `priority` 数值越小越先执行（默认 `100`），`timeout` 默认 5 秒（小于或等于 0 表示不限制执行时间）。
- `server_scope=True` 的 Hook 不受场景模块开关限制，仍受全局停用与平台范围限制。
- 带名称的 Hook 按 `<模块名称>.<钩子名称>` 注册。`Bot.Hook.trigger("greet.count")` 仅调用对应回调，传入模块名称（例如 `"greet"`）时按优先级执行该模块全部带名称的 Hook。

### 订阅平台事件（`@greet.event`）

`@greet.event()` 用于订阅适配器上报的平台事件，例如在新成员入群时记录日志或发送欢迎语。使用该装饰器前，需要在 `module()` 中声明 `event=True`。

示例：

```python
from akaribot.core.api import Bot, Logger


@greet.event("member_joined", available_for="QQBot|Group")
async def _(event: Bot.EventInfo):
    Logger.info(f"新成员加入: {event.target_id}, {event.sender_id}")
```

将事件目标转换为会话对象并发送欢迎消息后，群聊中的效果如下：

<ChatExample
  :log="[
    '--- 新成员加入了群聊 ---',
    '机器人：欢迎新朋友加入！发送 `~greet` 可以打个招呼哦。',
  ]"
/>

### `HookPoint` 阶段速查

核心解析器当前提供 <DocMetric name="core.hook_points" /> 个阶段入口，按消息从进入系统到发回平台的顺序排列如下：

<FactList source="core.hook_points" />

## 第六步：完善包结构、扩展能力与常用工具

### 完整包结构与清单

当 `greet` 需要包含配置表与数据库时，完整目录结构如下：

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

`pyproject.toml` 声明依赖与入口点，`manifest.toml` 声明包元数据（实际版本范围以包根目录 `pyproject.toml` 为准）。

示例：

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
| `assets` | 只读静态资源目录，未设置时使用导入包根目录 |
| `migrations`、`config_migrations` | 数据库迁移与配置迁移目录 |
| `config_table`、`config_schema_version` | 配置表名与新配置初始结构版本（默认 `1`） |
| `provides_modules` | 该包提供的模块名称列表 |
| `owned_tables` | 数据清理时属于该包的数据表列表 |
| `credential_fields` | 启动前用于检查多实例重复的登录信息字段 |

模块代码仅需从 `akaribot.core.api` 导入所需公开接口。包的依赖排序、热重载与失败排查细节，参见[架构](architecture.md)。

### 按需接入进阶能力

当模块需要权限控制、独立配置、数据表或多语言文案时，可按需查阅对应专题文档：

| 需求 | 常见做法 | 详细指南 |
| --- | --- | --- |
| 限制调用权限 | 在 `module()` 或 `@command()` 中声明权限门槛，或在运行时调用 `msg.check_permission()` 动态判断 | [权限](permissions.md) |
| 提供模块配置 | 在 `config.py` 中使用 `@on_module_config("greet")` 声明配置表，并在 `locales/zh_cn.json` 补充字段注释 | [配置](config.md) |
| 持久化业务数据 | 在 `database/models.py` 中继承 `DBModel` 定义数据表，并在 `manifest.toml` 的 `owned_tables` 中声明 | [数据库](database.md) |
| 管理多语言文案 | 所有用户可见回复使用 `I18NContext("key", **参数)`，统一维护在 `locales/zh_cn.json` | [本地化](i18n.md) |

### 常用业务工具

核心库内置了冷却、花瓣积分与小游戏状态 3 个高频工具，可直接在命令中调用。例如，为 <CommandInline command="greet" /> 加上 30 秒冷却：

```python
from akaribot.core.api import Bot, CoolDown, I18NContext


@greet.command("daily {{I18N:greet.help.daily}}")
async def _(msg: Bot.MessageSession):
    remaining = CoolDown("greet_daily", msg, delay=30).check()
    if remaining:
        await msg.finish(I18NContext("greet.message.cooldown", seconds=int(remaining)))
        return
    await msg.finish(I18NContext("greet.message.daily_ok"))
```

3 个常用工具的适用场景与入口如下：

| 工具 | 适用场景 | 常用入口 |
| --- | --- | --- |
| `CoolDown` | 按用户或整个场景限制触发频率 | `CoolDown(key, msg, delay, whole_target=False)`、`CoolDown.for_command(command, msg, default=0.0)`（优先读取场景命令级冷却覆盖），`check()` 返回剩余秒数 |
| 花瓣工具 | 查询、签到获取或增减用户的花瓣余额并发送提示 | `gained_petal()`、`lost_petal()`、`cost_petal()`、`sign_get_petal()`、`reset_petals_if_due()` |
| `PlayState` | 按会话保存小游戏的运行状态（默认 3600 秒过期） | `PlayState(game, msg)`，`running()` 标记运行中，`disable()` 取消等待中的交互 |

使用 `PlayState.update()` 写入自定义字段时，禁止覆盖 `_status`、`_generation` 与 `_session` 这 3 个保留键。

### 管理运行时资源

若模块需要保存跨重载的内存状态、管理缓存目录或启动后台协程，请优先使用模块对象提供的资源管理接口（`greet.*`）。这些资源由框架在重载与退出时统一清理，常用方法如下：

| 方法 | 用途 |
| --- | --- |
| `greet.state()` | 保存跨热重载不丢失的进程内状态 |
| `greet.cache()` | 创建随模块版本变化自动失效的缓存 |
| `greet.resource()` | 延迟加载外部资源，并在模块卸载或退出时自动释放 |
| `greet.cache_path()` | 获取框架管理的模块缓存目录 |
| `greet.cleanup()` | 注册模块退出时的清理回调 |
| `greet.spawn()` | 启动由框架跟踪生命周期的后台异步任务 |

此外，同一用户已有命令正在执行时，框架会自动拒绝该用户并发发起的新命令并提示稍后再试，模块无需自行编写防重入锁。

执行锁租约最长保持 15 分钟，超时后自动回收，防止异常中断导致锁无法释放。无需互斥的命令可在 `@command()` 中声明 `parallel=True`。

## 相关文档

- 发送、等待、消息链与消息元素的完整参数说明，参见[消息 API](message-api.md)。
- `akaribot.core.api` 全部公开符号清单，参见[公开 API](public-api.md)。
- 模块在 Server 内的加载与执行流程，参见[架构](architecture.md)。
