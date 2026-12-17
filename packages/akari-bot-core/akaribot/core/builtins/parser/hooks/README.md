# Parser 入口 Hook API

Hook 允许模块在消息解析与出站发送的固定阶段介入处理，适用于权限拦截、别名改写、异常处理与统计观察。

模块既可以通过 `@module.hook(point=...)` 订阅解析器阶段，也可以通过 `@module.hook("name")` 注册带名称的 Hook 供其他模块触发。

## 带名称的 Hook

带名称的 Hook 通过 `Bot.Hook.trigger("module.name", session_info=..., args=...)` 调用。它与解析器 Hook 共享模块启用状态、平台过滤、运行时版本（runtime generation）、超时控制及取消清理流程：

- `module.name`：执行指定名称的 Hook，返回最后一个成功回调的返回值。异常直接传播给调用方。
- `module`：按优先级执行该模块全部未指定 `point` 的带名称 Hook。单个回调执行失败时，框架会记录异常日志并继续执行后续回调，各回调的返回值不向广播调用方汇总。
- 带名称的 Hook 默认最长执行时间为 5 秒，可通过 `@module.hook(..., timeout=...)` 覆盖。传入 `timeout<=0` 时表示不限制执行时间。
- 带名称的 Hook 根据传入的 `session_info` 检查 `available_for` 与 `exclude_from` 平台范围。未传入会话时，仅执行面向全平台的订阅。

测试与定时任务的模拟调用同样必须通过该触发入口执行，禁止直接读取 `ModulesManager.modules_hooks` 并调用回调函数。

## 快速开始

以下示例在 `COMMAND_PREPARE` 阶段注册解析器 Hook，满足拦截条件时终止当前消息的处理：

```python
from typing import TYPE_CHECKING

from akaribot.core.builtins.parser.hooks import HookPoint
from akaribot.core.component import module

if TYPE_CHECKING:
    from akaribot.core.builtins.bot import Bot

ext = module("example-ext", hidden=True)


@ext.hook(point=HookPoint.COMMAND_PREPARE, priority=10, name="policy")
async def _(ctx: "Bot.ParserHookContext"):
    # ctx.msg / ctx.session_info / ctx.data / ctx.module_name
    if should_block(ctx.msg):
        return ctx.Stop(scope=ctx.StopScope.MESSAGE)
    return ctx.Continue()
```

## 入口一览

解析器按消息生命周期分为 5 个阶段：会话与消息（`SESSION_*`、`MESSAGE_NORMALIZED`）、命令处理（`COMMAND_*`）、正则匹配与通道认领（`REGEX_*`、`CHANNEL_CLAIM`）、执行结果（`EXECUTION_*`、`FINISHED`）以及出站发送（`OUTGOING_*`）。

完整的 `HookPoint` 枚举定义位于同目录的 [points.py](points.py)，面向模块开发者的阶段速查表参见[模块开发](../../../docs/module-development.md)。

## 结果类型

- `Continue()`（或 `None`）：继续执行后续流程。
- `RewriteTrigger(trigger_msg)`：提交新的触发文本，并继续执行同入口的后续 Hook。
- `Stop(message=..., scope=CANDIDATE|MESSAGE)`：拦截当前候选模块或整条消息的处理。在出站入口中表示取消本次发送。
- `RecoveryProposal(trigger_msg, command_first_word, display)`：提供命令纠错与恢复建议。
- `Handled()`：标记异常已处理，仅允许在错误入口返回。

返回值无效时，框架按单个 Hook 执行失败处理，并继续执行后续 Hook。

## SessionDraft

`SESSION_DRAFT_POINTS` 上的每个 Hook 均获得独立草稿。Hook 执行成功时框架调用 `commit()`，失败或超时则调用 `revoke()`。

可写字段包括 `tmp`、`prefixes`、`messages`、`bot_name`、`muted` 与 `locale_lang`。

写入 `locale_lang` 的值必须为非空且非纯空白字符串。若传入 `None` 或空字符串等无效值，草稿会抛出 `SessionDraftError` 并保留原字段值。

未修改语言且原会话未设定语言时，读取 `locale_lang` 仍返回 `None`。

读取 `ctx.session_info` 中的容器字段时会返回独立副本。Union 对象关系映射（ORM）实例及关联对象仅允许读取属性，禁止调用其方法。

以下示例在 `COMMAND_PREPARE` 阶段向草稿写入临时数据：

```python
@ext.hook(point=HookPoint.COMMAND_PREPARE)
async def _(ctx: "Bot.ParserHookContext"):
    ctx.draft.set_tmp("tag", "1")
    return ctx.Continue()
```

会话身份、权限、ORM 对象与执行锁不包含在 `SessionDraft` 中。

## 出站

`OUTGOING_BEFORE_SEND` 阶段可通过 `ctx.outgoing` 改写 `chain` 与 `quote`，递归发送时跳过嵌套改写。`OUTGOING_SENT` 与 `OUTGOING_FAILED` 仅用于结果观察。

结果观察中的 `chain` 为改写后经过过滤、平台转换与安全检查的实际发送内容，`message_ids` 来自平台返回值。

构建快照或执行观察 Hook 失败时，框架仅记录错误日志，并保留已发送消息的返回结果或原始发送异常。外部取消与进程退出异常仍然向上传播。

`send_direct_message()` 仅将消息提交至任务队列，提交成功仅表示队列已接收投递，因此该方法不触发 `OUTGOING_SENT`。提交至队列本身失败时，该方法触发 `OUTGOING_FAILED`。

## 执行规则

- 同一入口的 Hook 按优先级升序、模块名称与订阅 ID 依次串行执行。
- 单个 Hook 抛出异常、执行超时或触发 `SessionFinished` 等控制流异常时，框架忽略该回调结果并继续执行后续 Hook。
- 外部传入的 `CancelledError`、`SystemExit` 与 `KeyboardInterrupt` 继续向上传播。
- 模块的 `_db_load` 或 `load` 为 `False` 时，跳过该模块的 Hook。
- 订阅绑定至构建时的模块版本（module generation），热重载后自动跳过旧版本回调。
- 单个 Hook 的 `timeout` 默认为 5 秒，可按订阅覆盖。传入 `<=0` 时不限制执行时间。
- `available_for` 与 `exclude_from` 的平台过滤规则与命令一致。
- 当前入口无订阅时，解析器跳过模块扫描。

## 故障边界

编写 Hook 时请遵守以下约束：

- 需要拦截候选模块或消息时请返回 `Stop`，禁止调用 `msg.finish()` 或抛出 `SessionFinished`。
- 禁止在观察入口拦截原异常或改写执行结果。
- 修改可写字段必须通过 `SessionDraft` 提交，禁止直接修改 `SessionInfo` 的身份字段。

## 内置订阅方

- `akaribot/modules/core/hooks/policies.py`：负责入站过滤、冷却、权限检查、正则路由、机器人被禁止发言时拦截出站消息及默认命令反馈。
- `akaribot/modules/core/hooks/errors.py`：负责异常反馈与错误详情格式化。
- `akaribot/modules/core/hooks/retired.py`：负责退役客户端路由与通道避让。
- `akaribot/modules/core/admin_tools/alias.py`：负责自定义别名改写。
- `akaribot/modules/core/hooks/routing.py`：负责同通道消息认领。
- `akaribot/modules/core/hooks/tos.py`：负责服务条款临时封禁、令牌桶频率限制与违规上报，并注册带名称的 Hook `tos.check_temp_ban`、`tos.remove_temp_ban` 与 `tos.report`。4 项强制检查不限制执行时间，故障时返回消息级 `Stop` 拦截消息。
- `akaribot/modules/core/hooks/telemetry.py`：负责 `AnalyticsData` 与 `Info` 统计计数。
- `akaribot/modules/core/hooks/typo.py`：负责生成命令纠错建议 `RecoveryProposal`。
