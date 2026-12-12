# 模块开发

本文说明从创建第一个模块到使用命令、多轮交互、正则、定时任务与 Hook 的完整开发流程。阅读前建议具备 Python 异步编程基础，并已通过[核心运行时](index.md)了解整体结构。

按当前阶段选择阅读起点：

- **首次编写模块**：按前半部分“准备工作 → 对话示例与排错”逐步操作，先跑通最小模块 `greet`。
- **已熟悉基础流程**：可直接跳转至“包结构与清单”及后续章节，按需查阅命令模板、交互等待、定时任务与 Hook 用法。

## 准备工作

打开终端并进入实例目录，启动终端界面：

```bash
akaribot tui
```

界面左侧为页面列表，右侧为当前页面。点击侧边栏中的“开发”，或按 Ctrl+← / Ctrl+→ 切换页面。焦点在侧边栏时，使用 ↑ / ↓ 选择条目并按 Enter 键打开。

![开发页：上方为实例与工作区信息，中间为已安装包的清单，底部为操作按钮与所选包的详情](assets/tui-dev-packages.png)

开发页上方显示当前实例、工作区路径与远端源，中间表格列出已安装的包，底部展示所选包的版本、可编辑安装状态与核心 API 兼容区间。按 `n` 键打开“新建包”对话框。

## 生成第一个模块

![新建包对话框：名称、类型与目标目录，下方为生成选项](assets/tui-dev-new-package.png)

在“新建包”对话框中按以下内容填写：

| 字段 | 本次填写 | 说明 |
| --- | --- | --- |
| 名称 | `greet` | 模块名，建议使用小写字母、数字和下划线，不得包含空格或斜杠 |
| 类型 | 模块 | 默认值，本教程保持“模块” |
| 目标目录 | `akari-modules` | 相对工作区根目录（未配置工作区时相对实例根目录），将生成 `akari-bot-module-greet/` |
| 生成配置 | 不勾选 | 后续按需补充 `config.py` |
| 生成数据库 | 不勾选 | 后续按需补充 `database/` |
| 生成测试 | 勾选 | 默认勾选，保留一条集成测试 |

按 Tab 键切换输入项，按空格键切换复选项，按 Enter 键提交（按 Esc 键放弃）。生成完成后按 `o` 键可查看完整输出日志，新建包会出现在开发页列表中。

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

### 初始代码

`akaribot/modules/greet/__init__.py` 的初始内容如下：

```python
"""greet 模块。"""

from akaribot.core.api import (
    Bot,
    I18NContext,
    module,
)

mod = module(
    "greet",
    desc="{I18N:greet.help.desc}",
    doc=True,
)


@mod.command()
async def _(msg: Bot.MessageSession):
    await msg.finish(I18NContext("greet.message.hello"))
```

说明：

- `module()` 声明模块名称与帮助简介。
- `@mod.command()` 未传模板时注册默认命令，调用形式为 `~greet`。
- `msg.finish()` 发送由 `I18NContext` 渲染的本地化文案，并结束本次会话处理。

对应的默认文案位于 `locales/zh_cn.json`：

```json
{
    "greet.help": "执行 greet 的默认命令。",
    "greet.help.desc": "greet 模块。",
    "greet.message.hello": "Hello World!"
}
```

## 修改第一条回复

打开 `locales/zh_cn.json`，修改 `greet.message.hello`：

```json
"greet.message.hello": "你好，世界！"
```

若生成时勾选了测试，同步更新 `tests/test_greet.py` 中的预期文案，避免断言失败：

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

## 安装并启用

生成的包需要安装至实例后才能被加载。在 TUI 中切换到侧边栏“模块”页面：

![模块页：搜索 greet 后，右侧显示发行包、安装状态与装载状态](assets/tui-modules-greet.png)

1. 按 `i` 键打开安装对话框，输入生成输出区显示的包绝对路径。
2. 选择“下一步”，按提示选择“可编辑安装本地目录”开始安装。可编辑安装直接引用源码，后续修改代码无需重新安装。
3. 若实例正在运行，模块会直接加载。实例未运行时，将在下次启动时加载。
4. 在聊天会话中由场景管理员执行启用命令：

```text
~module enable greet
```

修改源码后，可重启实例，或由超级用户在会话中执行 `~module reload greet` 立即重载。

## 对话示例与排错

以下示例假定 `greet` 已安装并在当前场景启用：

<ChatExample
  :log="[
    '用户：~module enable greet',
    '机器人：成功：开启模块“greet”。',
    '用户：~greet',
    '机器人：你好，世界！',
  ]"
/>

若执行 `~greet` 后无响应，按以下顺序排查：

- 确认模块已安装：返回 TUI“模块”页面，按 `/` 键搜索 `greet`，确认状态为已安装。
- 确认场景已启用：在会话中执行 `~module list` 核对启用状态。
- 确认修改已生效：修改文案或代码后，执行 `~module reload greet` 或重启实例。

## 包结构与清单

完整功能模块的典型包结构如下：

```text
akari-bot-module-<name>/
  pyproject.toml
  akaribot/modules/<name>/
    __init__.py         module() 声明与命令/任务/Hook
    config.py           @on_module_config 配置模板（可选）
    database/models.py  DBModel 数据模型（可选）
    locales/zh_cn.json  文案与配置注释
    manifest.toml       包元数据清单
```

`pyproject.toml` 声明依赖与入口点，`manifest.toml` 声明包元数据：

```toml
# pyproject.toml
dependencies = ["akari-bot-core"]

[project.entry-points."akaribot.modules"]
dice = "akaribot.modules.dice"

# manifest.toml
schema = 1
requires_core_api = ">=1,<2"
config_table = "module_dice"
provides_modules = ["dice"]
```

示例仅列出包名，实际版本范围以包根目录 `pyproject.toml` 的 `dependencies` 为准。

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

说明：

- `PackageRegistry` 读取已安装包声明的模块入口，并按依赖关系决定加载顺序。模块仅依赖 `akaribot.core.api`。
- 安装、卸载与重载在 JobQueue 处理完存量任务且 Scheduler 进入维护状态后执行。加载失败详情记录在 `.cache_loader` 中。

## 声明模块与命令

### 声明模块

```python
from akaribot.core.api import Bot, I18NContext, module

dice = module("dice", alias=["rd", "roll"], desc="{I18N:dice.help.desc}", doc=True)
```

`module()` 常用参数如下：

| 参数 | 说明 |
| --- | --- |
| `module_name` | 命令首词，同时作为模块唯一标识 |
| `alias` | 别名，可传字符串、列表或 `{别名: 完整命令}` 映射 |
| `desc` / `doc` / `hidden` | 帮助简介、在线文档开关与隐藏标记 |
| `recommend_modules` / `base` / `load` | 推荐模块、强制启用（基础模块）与加载开关 |
| `rss` / `regex` / `event` | 声明依赖的平台能力，影响场景是否允许启用 |
| `required_admin` / `required_superuser` / `required_base_superuser` | 模块级权限门槛 |
| `required_bot_permissions` | 启用前要求机器人具备的平台权限 |
| `suppress_invalid_prompt` / `available_for` / `exclude_from` | 提示开关与适用平台范围 |

### 注册命令与参数模板

使用 `@<模块>.command()` 绑定命令，模板字符串同时定义参数解析规则与帮助文案：

```python
@dice.command("<dices> [<dc>] {{I18N:dice.help}}")
async def _(msg: Bot.MessageSession, dices: str, dc: int | None = None):
    await msg.finish(I18NContext("dice.message.result", dices=dices))
```

模板语法分为四类：

- `<name>`：位置参数，映射到同名函数参数，未传入时取默认值或 `None`。
- `[flag]`：标志选项，标注为 `bool` 时直接解析为布尔值。
- `[-b]`、`[--foo <bar>]`：连字符选项，`-l` 与 `--l` 等价，选项名中的下划线自动按连字符匹配。仅含单个子参数时可直接以子参数名接收，无法作为标识符的元素使用 `Param` 标注。
- `{{I18N:key}}`：置于模板末尾的帮助文案键，不参与参数解析。

补充规则：

- `int`、`float`、`bool` 按函数类型标注自动转换，转换失败抛出 `InvalidCommandFormatError`。
- 单个命令可注册多个模板，通过 `priority` 控制匹配优先级（数值越大越优先）。
- 标注为 `Bot.MessageSession` 的参数由框架注入，解析结果同时保存在 `msg.parsed_msg`。
- 非基础模块默认需要在场景内启用后方可执行。若需在未启用时也可触发，可声明 `available_without_enable=True`：

```python
@dice.command("verify <token> {{I18N:dice.help.verify}}", available_without_enable=True)
async def _(msg: Bot.MessageSession, token: str):
    ...
```

## 等待用户交互

需要在命令执行过程中暂停并收集后续回复时，调用 `MessageSession` 的等待方法：

| 方法 | 适用场景 | 返回值 |
| --- | --- | --- |
| `wait_confirm()` | 确认是或否 | `bool` |
| `wait_next_message()` | 收集同一用户的下一条消息 | `MessageSession` |
| `wait_reply()` | 要求用户引用提示消息回复 | `MessageSession` |
| `wait_anyone()` | 收集场景内任意成员的回复 | `MessageSession` |

等待方法默认超时 120 秒，等待期间释放执行锁并在返回前重新获取。

超时、取消或重新获取锁失败时抛出 `WaitCancelException`。仅需定时暂停时可调用 `await msg.sleep(3)`。

```python
from akaribot.core.api import Bot, I18NContext, WaitCancelException
```

### 等待确认

```python
@greet.command("reset")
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

`wait_confirm()` 默认引用原消息，并在收到回复后删除提示。执行不可逆操作时，可传入 `confirm_token` 要求用户原样回复口令。

### 收集下一条消息

```python
@greet.command("rename")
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

等待期间用户发送的命令仍会正常执行，等待保持挂起直至收到非命令消息或超时。

### 等待引用回复与任意成员回复

```python
@greet.command("apply")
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

平台不支持引用回复时，`wait_reply()` 自动转为等待下一条消息，传入 `all_=True` 可接受任意成员回复。

若需直接让场景内任意成员抢答或投票，使用 `wait_anyone()`：

```python
@greet.command("quiz")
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

<NoticeBox type="warning" title="等待异常">

`WaitCancelException` 与 `SessionFinished` 继承自 `BaseException`，普通的 `except Exception` 无法捕获。

等待超时、用户取消与会话结束需要分别捕获处理。

</NoticeBox>

## 正则匹配与定时任务

### 正则匹配

不需要命令前缀、直接按文本格式触发时，使用 `@<模块>.regex()`：

```python
import re

from akaribot.core.api import Bot, I18NContext, PlainElement


@bili.regex(
    r"av(\d+)\b",
    flags=re.I,
    mode="A",
    desc="{I18N:bilibili.help.regex.av}",
    element_filter=(PlainElement,),
)
async def _(msg: Bot.MessageSession):
    for video_id in msg.matched_msg[:5]:
        await msg.send_message(f"找到 av{video_id}")


@greet.regex(r"签到 (\d+)", mode="M")
async def _(msg: Bot.MessageSession):
    count = int(msg.matched_msg.group(1))
    await msg.finish(I18NContext("greet.message.sign", count=count))
```

说明：

- `mode="A"` 使用 `findall` 查找全部匹配并去重，`msg.matched_msg` 为匹配元组。
- `mode="M"` 使用 `re.match` 从开头匹配，`msg.matched_msg` 为 `Match` 对象。
- 常用选项：`element_filter=(PlainElement,)` 仅匹配纯文本、`trigger_once_startup=True` 每场景启动后仅触发一次、`skip_long_message_confirm=True` 跳过超长消息确认。
- 正则处理函数在每条消息到达时均可能被检查，逻辑应保持轻量。

### 定时任务

`@<模块>.schedule()` 注册后台计划任务。任务函数没有会话上下文，需要主动推送时调用 `Bot.post_message()`：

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

说明：

- 支持 `CronTrigger`、`IntervalTrigger`、`DateTrigger`，以及 `AndTrigger`、`OrTrigger` 组合触发器。同一函数可叠加多个 `@schedule`。
- `IntervalTrigger` 受配置项 `schedule_interval_multiplier` 的倍数缩放影响，便于测试阶段缩短周期。
- `Bot.post_message()` 仅向已启用该模块的场景发送消息。

## Hook 与平台事件

Hook 挂载在消息处理链的固定阶段，用于统计、拦截出站消息或统一处理错误，而不替代命令。

### 常用 Hook 场景

```python
from akaribot.core.api import Bot, HookPoint, I18NContext, Logger


# 命令执行完成后记录统计
@greet.hook(point=HookPoint.EXECUTION_FINISHED, priority=50, name="count")
async def _(ctx: Bot.ParserHookContext):
    if ctx.module_name != "greet":
        return
    Logger.info(f"greet 执行完成: {ctx.command_first_word}")


# 拦截出站消息（返回 ctx.Stop() 取消发送，或修改 ctx.outgoing.chain）
@greet.hook(point=HookPoint.OUTGOING_BEFORE_SEND, priority=10, name="mute_guard")
async def _(ctx: Bot.ParserHookContext):
    if ctx.session_info.fetch and ctx.session_info.muted:
        return ctx.Stop()


# 统一处理已知异常（返回 ctx.Handled() 阻止默认错误日志）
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

- `priority` 越小越先执行（默认 `100`）。`timeout` 默认 5 秒，小于或等于 0 表示不限时。
- `server_scope=True` 的 Hook 不受场景模块开关限制，仍受全局停用与平台范围限制。
- 带名称的 Hook 按 `模块名.钩子名` 注册。`Bot.Hook.trigger("模块.钩子")` 仅调用该模块回调，名称不含点号时广播至全部同名 Hook。

### 订阅平台事件

```python
from akaribot.core.api import Bot, Logger


@greet.event("member_joined", available_for="QQBot|Group")
async def _(event: Bot.EventInfo):
    Logger.info(f"新成员加入: {event.target_id}, {event.sender_id}")
```

`@<模块>.event()` 订阅适配器上报的平台事件，不进入命令解析流程，回调参数为 `EventInfo`。需要向事件来源发送消息时，先将目标转换为会话对象再调用发送方法。

### HookPoint 阶段速查

- **会话与消息**：`SESSION_READY`、`SESSION_BEFORE_WAIT`、`MESSAGE_NORMALIZED`。
- **命令处理**：`COMMAND_PREPARE`、`COMMAND_BEFORE_PARSE`、`COMMAND_BEFORE_EXECUTE`、`COMMAND_ROUTE`、`COMMAND_UNMATCHED`。
- **正则匹配**：`REGEX_ROUTE`、`REGEX_CANDIDATE`、`CHANNEL_CLAIM`、`REGEX_PREPARE`、`REGEX_BEFORE_EXECUTE`。
- **执行结果**：`EXECUTION_FINISHED`、`EXECUTION_ERROR`、`FINISHED`。
- **出站发送**：`OUTGOING_BEFORE_SEND`、`OUTGOING_SENT`、`OUTGOING_FAILED`。

## 权限、配置与持久化

模块中常见的横切能力均通过声明式接口接入，详细规则见各专题文档：

- **权限**：通过 `module()` 或 `@command()` 的 `required_admin`、`required_superuser`、`required_base_superuser` 与 `required_bot_permissions` 声明。运行时可用 `await msg.check_permission()` 或 `msg.check_super_user()` 动态判断。参见[权限](permissions.md)。
- **配置**：在 `config.py` 中用 `@on_module_config("<模块>")` 声明配置表 `module_<模块>`，并在 `locales/zh_cn.json` 中以 `config.comments.module_<模块>.<字段名>` 补充注释。参见[配置](config.md)。
- **数据库**：在 `database/models.py` 中继承 `DBModel` 并在 `Meta.table` 声明表名，同步登记至 `manifest.toml` 的 `owned_tables`，结构变更通过 `migrations/` 管理。参见[数据库](database.md)。
- **本地化**：所有用户可见文案使用 `I18NContext("key", **参数)`，仅编辑 `locales/zh_cn.json`。参见[本地化](i18n.md)。

## 常用工具与运行时资源

### 业务工具

- `CoolDown(key, msg, delay, whole_target=False)`：按用户或场景记录冷却，`check()` 返回剩余秒数。
- `gained_petal()`、`lost_petal()`、`cost_petal()`、`sign_get_petal()`、`reset_petals_if_due()`：查询或变更花瓣余额并提示。
- `PlayState(game, msg)`：按会话保存小游戏状态（默认 3600 秒过期）。`running()` 上下文管理器标记运行状态，`disable()` 取消挂起的等待任务。`_status`、`_generation`、`_session` 为保留键，不得通过 `update()` 覆盖。

### 框架托管资源

`Bind.Module` 提供与模块生命周期绑定的资源接口：

- `state()`：跨重载保留进程内状态。
- `cache()`：随版本变化自动失效的缓存。
- `resource()`：首次访问时加载，关闭时释放。
- `cache_path()`：获取由框架管理的缓存目录。
- `cleanup()`：注册退出清理回调。
- `spawn()`：创建由框架跟踪的后台任务。

同一用户已有命令处于执行状态时，框架会拒绝其新发起的命令并提示稍后再试。

## 相关文档

- 查阅发送、等待、消息链与消息元素的完整参数参见[消息 API](message-api.md)。
- 查阅 `akaribot.core.api` 全部公开符号参见[公开 API](public-api.md)。
- 了解模块在 Server 内的加载与执行链路参见[架构](architecture.md)。
