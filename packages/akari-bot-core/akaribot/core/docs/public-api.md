# 公开 API

本文按功能域分类整理 `akaribot.core.api` 与 `akaribot.core.api.adapters` 的主要公开接口。

若需要查看全部导出符号的完整签名与参数清单，参见自动生成的[完整 API 导出清单](api-reference.md)。

模块统一从 `akaribot.core.api` 导入所需符号，适配器额外导入 `akaribot.core.api.adapters`：

```python
from akaribot.core.api import Bot, I18NContext, MessageChain, Plain
```

## 快速导航

| 分类 | 核心符号 | 对应专题文档 |
| --- | --- | --- |
| 运行时与会话 | `Bot`、`MessageSession`、`SessionInfo`、`FetchedMessageSession`、`FinishedSession` | [消息 API](message-api.md) |
| 消息链与元素 | `MessageChain`、`I18NMessageChain`、`PlatformMessageChain`、`MessageNodes`、消息元素 | [消息 API](message-api.md)、[占位符](placeholders.md) |
| 模块、命令与 Hook | `module()`、`Bind.Module`、`CommandParser`、`ModulesManager`、`HookPoint` | [模块开发](module-development.md) |
| 配置、数据库与 RPC | `CFGManager`、`DBModel`、`SenderUnionInfo`、`TargetUnionInfo`、`ServerAPI`、`PlatformAPI` | [配置](config.md)、[数据库](database.md)、[JobQueue](queue.md) |
| 渲染、工具与运维 | `web_render`、`Logger`、`Locale`、`CoolDown`、`TokenBucket`、HTTP 与 URL 审计 | [WebRender](webrender.md)、[本地化](i18n.md) |
| 适配器专用接口 | `ContextManager`、`Features`、`BotState`、`client_init()`、`S3Storage` | [适配器开发](adapter-development.md) |

## 版本与兼容

- `akaribot.core.api.__api_version__` 读取 `core.registry.CORE_API_VERSION`，各成员包在 `manifest.toml` 的 `requires_core_api` 中声明兼容区间（官方包为 `">=1,<2"`）。
- 包注册前框架会校验兼容区间，不满足时拒绝注册并记录原因。
- `__all__` 列出全部公开导出名称，新增导出时必须同步更新 `__all__` 与来源映射。未就绪的配置相关符号支持首次访问时延迟解析，确保 CLI 可在配置加载前读取 `__api_version__`。

## 运行时与会话

### `Bot`

运行时主入口，负责保存全局状态、跨场景推送与会话获取：

- `Bot.MessageSession`：命令处理函数的参数类型，对应当前 `MessageSession` 实例。
- `Bot.post_message(module_name, message, session_list=None, **kwargs)`：向启用了指定模块的场景推送消息，同一通道仅投递一次，其余会话作为备用。
- `Bot.fetch_target(...)`：读取场景快照 `FetchedSessionInfo`，配合 `FetchedMessageSession.from_session_info()` 构造主动会话。
- `Bot.get_enabled_this_module(module_name)`：返回启用了指定模块的场景列表，常用于定时任务推送。
- `Bot.Hook.trigger(name, ...)`：触发通过 `@module.hook(name=...)` 注册的带名称 Hook。

### `MessageSession`

代表当前会话上下文，提供消息发送、等待交互、权限判断与执行锁管理（完整参数参见[消息 API](message-api.md)）：

- 发送与结束：`send_message()`（返回 `FinishedSession`）、`finish()`（发送后抛出 `SessionFinished`）、`delete()`。
- 交互等待：`wait_confirm()`、`wait_next_message()`、`wait_reply()`、`wait_anyone()`。等待期间释放执行锁，超时、取消或重新获取锁失败时抛出 `WaitCancelException`。
- 权限快照：`check_bot_state()` 返回 `BotState` 并写入 `SessionInfo.bot_state`。

### `SessionInfo`、`FetchedMessageSession` 与 `FinishedSession`

- `SessionInfo`：可跨进程传输的会话快照，包含 `target_id`、`target_from`、`sender_id`、`sender_name`、`client_name`、`bot_id`、`bot_name`、`locale`、`support_*` 与 `bot_state`。
- `FetchedMessageSession`：由 `FetchedMessageSession.from_session_info()` 创建的主动会话，继承 `MessageSession` 的发送与等待方法，不含 `session_info.messages`。
- `FinishedSession`：`send_message()` 的返回对象，通过 `FinishedSession.assign(session, message_id)` 构造，调用 `delete()` 撤回已发送消息。

## 消息链与元素

### 消息链类

- `MessageChain`：核心消息链。`create()` 创建空链，`assign()` 从字符串、元素或列表构造（传入已有消息链时原样返回），`is_safe` 执行敏感信息扫描，`to_str()` 序列化为文本。
- `I18NMessageChain`：`assign(values)` 按语言代码映射消息链，必须包含 `default`。
- `PlatformMessageChain`：`assign(values)` 按平台名映射消息链，必须包含 `default`。匹配优先级为 `PlatformMessageChain` > `I18NMessageChain` > `MessageChain`。
- `MessageNodes`：`assign(values, name=None)` 组合合并转发节点，`is_safe` 检查所有节点。平台不支持时自动渲染为图片。

### 消息元素与辅助函数

- 便捷构造器：`Plain`、`Image`、`Audio`、`Video`、`Markdown`、`Embed`、`EmbedField`、`Url`、`Mention`、`ActionText`、`Button`、`ButtonFrame`、`FormattedTime`、`I18NContext`、`Raw`。对应可序列化模型类为 `*Element`，基类为 `BaseElement`。
- 按钮布局：`ButtonPermission`、`ButtonRows`、`arrange_buttons()`、`build_button_rows()`。
- 解析与转换：`get_message_chain()` 将多平台或多语言消息链解析为当前会话可用的 `MessageChain`。`match_kecode()` 与 `escape_special_char()` 负责 KE 码解析与结构字符转义。

## 模块、命令与 Hook

### `module()` 与 `Bind.Module`

`module(name, ...)` 声明模块并返回 `Bind.Module`，常用装饰器如下：

- `command(template, ...)`：绑定命令模板与处理函数。
- `regex(pattern, mode="M", ...)`：绑定正则（`mode="M"` 开头匹配，`mode="A"` 全文查找）。
- `schedule(trigger)`：绑定定时任务，支持 `CronTrigger`、`IntervalTrigger`、`DateTrigger`、`AndTrigger`、`OrTrigger`。
- `hook(point=..., priority=..., name=...)`：绑定 Hook，`priority` 越小越优先。
- `event(event_name, ...)`：订阅平台事件，回调接收 `EventInfo`。

### `CommandParser`、`ModulesManager` 与 `ModuleRuntimeManager`

- `CommandParser`：按命令模板解析输入，通过 `return_formatted_help_doc(locale=None)` 生成按权限过滤的帮助文本。
- `ModulesManager`：管理模块注册、别名与依赖，提供 `load_module()`、`reload_module()` 与 `get_module_and_alias_first_words()`。
- `ModuleRuntimeManager`：通过 `get_or_create(module_name)` 管理 `ModuleRuntime`（`get()`、`get_state()`），状态模型为 `ModuleStatus`。

### `HookPoint` 与返回值

`HookPoint` 定义消息处理链各挂载点，Hook 回调可返回：

- `Handled`：声明已处理完毕。
- `Stop` 与 `StopScope`：按指定作用范围终止后续流程。
- `RecoveryProposal`：向调用方返回恢复建议。

## 配置、数据库与跨进程接口

### `CFGManager` 与配置模板

- `CFGManager`：`load()` 合并全局默认层与用户层，`save()` 仅写回变动的用户配置，`get()` 按字段读取，`delete()` 删除用户层键使其回退默认值，`edit_write()` / `edit_delete()` 用于明确授权的交互编辑。
- 配置模板与装饰器：`CoreConfig`、`BaseConfig`、`CoreSecretConfig`、`Secret`、`on_module_config()`、`on_bot_config()`。

### `DBModel` 与 Union 数据表

- `DBModel`：业务模型基类，提供 `get_by_target_id()` 与 `get_by_sender_id()`。迁移辅助为 `MigrationContext` 与 `fetch_module_db()`。
- Union 模型与常量：`SenderUnionInfo`、`TargetUnionInfo`、`SenderUnionBind`、`TargetUnionBind`、`UNION_SCOPE_SENDER`、`UNION_SCOPE_TARGET`、`union_mutation()`。
- 内置模型与元数据：`StoredData`、`ModuleStatus`、`AnalyticsData`、`JobQueuesTable`、`get_model_names()`、`get_model_fields()`。

### `ServerAPI`、`PlatformAPI` 与 `RpcError`

- `ServerAPI`：模块与平台进程调用 Server 的 RPC 接口（`receive_message()`、`receive_event()`、`trigger_hook()`、`direct_message()`、`report_error()`、`get_bot_version()`、`get_web_render_status()`、`get_runtime_stats()`）。
- `PlatformAPI`：Server 调用平台进程的 RPC 接口（收发消息、撤回、禁言、踢出、封禁、权限查询与权限组、表情回应、输入状态、上下文保活与 `call_onebot_api()`）。
- `RpcError`：RPC 异常基类，子类区分不可达、超时、取消、方法不存在与协议错误。

## 渲染、工具与运维

### WebRender 与图像辅助

- 渲染服务：`web_render`、`init_web_render()`、`check_web_render_status()`、`close_web_render()`。
- 截图选项：`PageScreenshotOptions`、`SectionScreenshotOptions`、`SourceOptions`、`RawOptions`。
- 图像转换：`ImageTable`、`image_table_render()`、`msgchain2image()`、`svg_render()`。

### 日志、本地化与身份

- `Logger`：分级日志输出，模块无需自行配置日志器。
- `Locale`、`lang_list`：`Locale.t()` 按键翻译，`Locale.t_str()` 替换字符串内嵌键。
- `Info`：`Info.instance_id` 获取当前实例 ID，`Info.resolve_client_name(platform_name)` 解析客户端名称。

### 限流、缓存与随机

- `CoolDown`、`TokenBucket`：按时间间隔或令牌桶速率限制调用频率。
- `ExpiringTempDict`：带过期时间的临时字典，读取时自动清理过期项。
- `Random`、`SecureRandom`：常规随机数与安全随机源（用于令牌或验证码）。

### HTTP、文本、URL 审计与运维

- HTTP：`get_url()`、`post_url()`、`request_url()`、`download()`。
- 文本与数据：`chunk_list()`、`truncate_text()`、`converter`。
- URL 审计：`GlobalURLAllowlist`、`GlobalURLBlocklist`、`URLRule`、`evaluate_url_policy()`。
- 运维：`run_sys_command()`、`restart`、`send_email()`。

## 适配器接口

`akaribot.core.api.adapters` 收录仅供平台适配器使用的接口。

与模块共有的 `Bot`、`SessionInfo`、消息元素等仍从 `akaribot.core.api` 导入：

- **核心基类与能力**：`ContextManager`、`PlatformAPI`、`Features`、`BotState`。
- **生命周期与队列**：`client_init()`、`client_cleanup()`、`check_queue()`。
- **存储与临时目录**：`Temp`、`S3Storage`、`S3StorageAPI`。
- **按钮辅助**：`BUTTON_TOKEN_PREFIX`、`RegisteredButton`、`ButtonState`、`ButtonConsumeResult`、`consume_button()`、`register_button_rows()`。
- **媒体辅助**：`compress_image()`、`compress_media_chain()`、`resolve_media_path()`、`image_split()`。

详细实现方式参见[适配器开发](adapter-development.md)。

## 完整导出清单

所有公开类、函数、常量、签名与参数的完整索引参见[完整 API 导出清单](api-reference.md)。
