# 架构

本文介绍 AkariBot 实例的进程模型、代码结构、消息收发流程，以及启动与停止生命周期。

按角色选择阅读范围：

- **模块开发者**：重点阅读“核心角色”与“消息收发流程”，了解模块与 Server 的交互方式即可。
- **适配器开发者与框架维护者**：建议通读全文，掌握进程启动顺序、退出码策略、计划任务与关闭流程。

## 核心角色

AkariBot 采用多进程与模块化多包架构。`core` 提供运行时与公共组件，内置模块、外部模块及平台适配器均作为独立成员包维护。

运行一个实例时，各进程分工如下：

| 进程 | 启动方式 | 职责 |
| --- | --- | --- |
| BotDaemon | `python -m akaribot.core.entrypoints.run` | 获取实例级锁，运行初始化前阶段（`pre-init`），启动并监控所有子进程 |
| `pre-init` | 守护进程以 `spawn`（Windows、macOS）或 `forkserver` 启动 | 唯一可写入配置的进程，补充缺失配置项、创建数据表并执行迁移 |
| 平台进程 | 默认每个实例对应 1 个独立进程（名称为 `client_name`），也可合并至共享宿主进程 `adapters-host` | 对接聊天平台 SDK，保存消息上下文与按钮状态 |
| Server | 进程名称为 `server` | 解析命令与正则，执行模块逻辑，运行计划任务 |
| jobqueue-hub | 进程名称为 `jobqueue-hub`（仅在启用内置 WebSocket 后端时启动） | 维护节点连接，路由跨进程调用并转发控制信号 |

守护进程在启动子进程前会设置环境变量 `AKARI_CONFIG_READONLY=1`，使平台进程与 Server 以只读方式访问配置。仅 `pre-init` 进程在写入前清除该标记。

适配器进程支持以下 2 种运行机制：

- **无数据库模式**：在 `websocket` 后端下，聊天平台适配器进程默认以无数据库模式运行。
  - 通过 `ServerAPI` 获取缓存 3 秒的 Union 快照，并将策略查询与违规记录交由 Server 执行。
  - 需要直接连接数据库的 `web` 适配器与 `database` 后端进程仍按常规流程初始化数据库。
- **共享宿主模式**：当 `[config].shared_adapter_host` 为 `true` 且轻量化适配器达到 2 个及以上时，守护进程会将它们合并至单个 `adapters-host` 进程并发运行。
  - 单个适配器异常时仅触发自身独立重启。
  - 列在 `isolated_adapters` 中的适配器（默认包含 `telegram`）与 `web` 适配器仍以独立进程运行。

实例根目录下的 `.bot.lock` 用于防止同一实例重复启动。若锁文件已被占用，新进程会立即退出（退出码为 `1`）。

## 代码结构

仓库采用多包工作区布局，各成员包按职责划分如下：

```text
packages/
  akari-bot-core/       akaribot.core 与内置模块 akaribot.modules.core
  akari-bot-s3/         akaribot.s3，core 的可选依赖组 s3
  akari-bot-smtp/       akaribot.smtp，core 的可选依赖组 smtp
  akari-bot-testing/    akaribot.testing
  akari-bot-cli/        akaribot.cli
  akari-bot-html2text/  内嵌的 html2text 副本
  akari-bot-assets-*/   字体、表情与品牌资源，分别单独打包
  modules/…             外部模块，导入路径 akaribot.modules.<名称>
  adapters/…            平台适配器，导入路径 akaribot.adapters.<名称>
```

说明：

- `akaribot`、`akaribot.modules`、`akaribot.adapters`、`akaribot.assets` 是无 `__init__.py` 的 PEP 420 命名空间目录。
- `akaribot.core`、`akaribot.s3`、`akaribot.smtp`、`akaribot.testing` 与各模块、适配器、资源包是常规包。
- 核心业务服务按领域集中在 `akaribot.core.services`（涵盖冷却、花瓣、小游戏、图像与媒体处理、敏感词检测、会话与存储数据等），`akaribot.core.utils` 仅保留通用工具函数。
- `akaribot.core.runtime` 提供基于 `ContextVar` 的 `CoreRuntime` 运行时容器，以及按当前运行事件循环隔离的 `LoopLocalLock` 与 `LoopLocalEvent` 同步原语。
- 包发现以 `pyproject.toml` 声明的入口点为准，仅在入口点缺失时才扫描目录。
- 执行 `akaribot <子命令>` 时，命令行工具（CLI）通过子进程调用 `python -m akaribot.core.entrypoints.{run,registry,config,db,peers,modules,rpc,data,docs}`。
- 数据查询与 TUI 浏览场景可通过 `python -m akaribot.core.entrypoints.data worker` 启动短期驻留的 NDJSON 工作进程，复用数据库连接并在空闲超时后自动退出。
- 仓库根目录保留 `bot.py`、`tester.py` 等兼容入口，通过 `sys.modules` 映射至当前实现。

## 消息收发流程

消息分为入站和出站 2 个方向。平台进程负责对接聊天平台 SDK，Server 负责解析消息与执行模块逻辑，两者通过 JobQueue 通信。

### 入站流程

1. 平台进程构造 `SessionInfo`（包含平台、场景、发送者、消息链与 `ctx_slot` 上下文槽位标识），再调用 `Bot.process_message()`。
2. `Bot.process_message()` 保存平台上下文并设置存活状态标记，通过 `ServerAPI.receive_message` 投递至 Server。处理结束后释放平台上下文。
3. Server 的 `parser()` 刷新会话信息，并执行 `SESSION_READY`、`SESSION_BEFORE_WAIT` 等 Hook。若当前存在等待该消息的任务，则优先交由该等待任务处理。
4. 消息分发至命令或正则路径：
   - 命令路径先解析别名，按最长前缀匹配选定模块。非并行命令（未声明 `parallel=True`）获取执行锁后，由命令模板解析参数。
   - 正则路径在 `REGEX_ROUTE` Hook 执行后遍历候选模块。
5. 模块处理函数通过 `MessageSession` 读取 `session_info`、`parsed_msg` 与 `trigger_msg`。

### 出站流程

1. `MessageSession.send_message()` 整理消息链，执行敏感词检查、媒体压缩与合规过滤。
2. 消息链经过 `OUTGOING_BEFORE_SEND` Hook 处理后，Server 通过 `PlatformAPI.send_message` 发起调用。
3. Server 依据 `owner_peer_id` 将调用路由至接收原始消息的平台进程，由其 `ContextManager` 执行实际发送并返回消息 ID。
4. 主动推送由 `Bot.post_message()` 发起，按场景组与消息通道筛选候选会话。每个通道先尝试首个候选会话，失败后按平台进程返回的备用会话列表依次重试。

## 进程与生命周期

以下内容面向适配器开发者与框架维护者，说明实例启动、异常重启、计划任务与有序关闭的内部顺序。

### 启动顺序

1. 守护进程确定语言并生成初始 `config.toml`（首次运行仅包含 `default_locale` 与 `config_version`）。
2. `pre-init` 子进程加载配置模板并补充缺失项，调用 `init_db(generate_schemas=True)` 创建数据表并执行启动迁移。
3. 守护进程检查同一平台的适配器实例是否存在重复登录信息或端口冲突，校验通过后逐个启动平台进程。
4. 若 JobQueue 使用内置 `websocket` 后端（`embedded` 模式），守护进程先启动 Hub 并等待其就绪，最长等待 10 秒。
5. 守护进程启动 Server 进程，此后每秒检查一次各子进程的运行状态。

### 退出码与重启

<FactList source="core.exit_codes" />

执行 <CommandInline command="restart" /> 时，系统先将发起重启的会话写入 `data/private/<client>/.cache_restart_author`，再调用 `akaribot.core.server.terminate.restart()` 通知主循环清理资源，随后以退出码 `33` 退出。

通过 WebUI 发起重启时，Web 进程会优先调用 `ServerAPI.request_restart`，由 Server 统一执行。若无法连接 Server，则由 Web 进程直接以退出码 `33` 退出。

守护进程收到退出码 `33` 后，按“平台进程 → Server → Hub”的顺序依次停止各子进程，再按操作系统类型重启进程：

- **POSIX 系统**：通过 `os.execv` 原地替换自身，保持 PID 不变并加载最新代码、重建 `forkserver`。
- **Windows 系统**：刷新导入缓存，随后重新启动子进程。

新启动的 Server 会在后台任务中等待目标平台进程以新的 `peer_id` 注册为 `ready` 状态（最长 60 秒），随后发送重启完成提示。等待期间，主循环仍可正常响应关闭信号。

模块加载失败的详情记录在 `.cache_loader` 中。

### Server 初始化

`akaribot.core.server.run.main()` 按以下顺序初始化运行环境：

```text
build_locale_snapshot(...)             构建语言快照
connect_locale_snapshot("akari-bot")   启用语言快照
init_async(send_prompt=False)          初始化数据库、模块、计划任务与密钥
JobQueueServer.check_job_queue()       注册节点并开始认领任务
JobQueueServer.wait_ready()            等待本实例注册完成
load_prompt(...)                       后台投递重启提示，不阻塞主循环响应停机
```

说明：

- `init_async()` 会注册每小时执行一次的 `hourly-background` 核心任务，用于清理过期队列记录与临时缓存。
- 主循环监听关闭事件与队列轮询任务。若轮询器异常退出，Server 进程会立即退出并交由守护进程处理。

### 计划任务

`SchedulerLifecycle` 统一管理模块任务（ID 为 `module:<模块>:<序号>`）与核心任务（ID 为 `core:<名称>`）：

- `CronTrigger` 与 `DateTrigger` 按设定时间触发，`IntervalTrigger` 按 `schedule_interval_multiplier` 倍数调整触发间隔。
- 每个任务同时仅允许运行单一实例（`max_instances=1`），错过触发时限后最多延迟 30 秒补充执行。
- 卸载、重载或关闭前，调度器进入维护时段，停止接收新任务，等待启动中的任务就绪并终止运行中的任务。维护期间，调度器会在启动前直接拒绝新提交的任务。

### 关闭顺序

Server 退出时，`cleanup_sessions()` 按固定顺序释放资源：

1. 停止接收新任务，并等待正在处理的队列任务完成。
2. 取消消息处理器并关闭计划任务调度器。
3. 停止后台初始化、关闭模块运行环境并执行已注册的清理回调。
4. 停止队列轮询器，依次关闭队列、WebRender 与数据库连接。

守护进程按“平台进程 → Server → Hub”的顺序终止子进程。Hub 最后退出，以确保关闭信号与结果正常传递。

## 相关文档

- 模块命令编写与交互流程，参见[模块开发](module-development.md)与[消息 API](message-api.md)。
- 平台接入与上下文管理实现，参见[适配器开发](adapter-development.md)。
- 跨进程 RPC 与信号机制说明，参见 [JobQueue](queue.md)。
- 配置分层与数据库初始化约束，参见[配置](config.md)与[数据库](database.md)。
