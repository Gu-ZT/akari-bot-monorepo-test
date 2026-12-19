# JobQueue

本文介绍 JobQueue 的常用通信接口、传输后端选型以及节点状态与关闭机制。阅读前建议先通过[架构](architecture.md)了解平台进程与 Server 的多进程关系。

不同角色对本页的关注点如下：

- **模块开发者**：通常无需直接调用 JobQueue，通过 `MessageSession` 收发消息时框架会自动完成跨进程通信。
- **适配器与框架开发者**：重点阅读“常用通信接口”与“后端选型与配置”，了解 `PlatformAPI`、`ServerAPI` 与 `@signal` 的调用约定。

## 常用通信接口

### RPC 调用

共享 RPC 接口约定声明在 `akaribot/core/queue/contracts.py`。

示例：

```python
from akaribot.core.queue.contracts import PlatformAPI, ServerAPI

message_ids = await PlatformAPI.send_message(session_info, message, quote=False)
modules = await ServerAPI.get_modules_list()
task_id = await PlatformAPI.post_message.submit(session_info, message, module_name)
```

说明：

- **调用方式**：直接 `await` 会等待远端执行结果，调用 `.submit()` 仅等待后端接收任务。`ContextManager` 上的平台方法由 `context_method()` 自动绑定，参数签名与原方法一致。
- **默认超时**：常规调用 120 秒，信号 30 秒，消息处理与发送最长 7200 秒，每个请求独立计时。
- **投递语义**：RPC 保证至少投递一次。发送消息、禁止发言等带有外部副作用的操作超时后，由调用方控制是否重试。
- **备用会话重试**：`PlatformAPI.post_message` 在目标通道失败时会沿 `SessionInfo.next_hops` 依次尝试备用会话，全部不可用时返回空列表。
- **异常类型**：远端业务异常会在调用端重新抛出，通信或协议层失败则抛出以下 `RpcError` 子类：
  - `RpcUnavailableError`：目标服务离线或连接不可用。
  - `RpcTimeoutError`：等待远端响应超时。
  - `RpcCancelledError`：请求在执行前或执行中被取消。
  - `RpcMethodNotFoundError`：远端未注册对应的 RPC 方法。
  - `RpcProtocolError`：请求数据格式或协议帧无效。

### 广播信号

信号按发送时刻的在线实例逐条投递，各接收端独立确认。

示例：

```python
from akaribot.core.queue.peer import PeerSelector
from akaribot.core.queue.rpc import signal


@signal("cache.invalidate", timeout=30)
async def invalidate_cache(version: int) -> None: ...


@invalidate_cache.bind(JobQueueServer)
async def invalidate_server_cache(version: int) -> None: ...


receipt = await invalidate_cache.emit(PeerSelector.role("server"), version=8)
report = await invalidate_cache.gather(PeerSelector.service("Server"), version=8)
```

说明：

- `.emit()` 仅发送信号，`.gather()` 等待各在线实例确认。
- 信号处理函数必须具备幂等性，重复接收时保持结果一致。带有版本号的数据以持久化状态为准。

## 后端选型与配置

<ModuleConfig table="jobqueue" secret />

通过 `jobqueue_backend` 选择 `websocket` 或 `database`。同一集群内所有进程必须使用相同后端，切换后需要重启进程。

| 比较项 | `websocket`（默认） | `database` |
| --- | --- | --- |
| 传输方式 | Hub 内实时路由 | 轮询 `job_queues` 数据表 |
| 离线任务 | 目标离线时直接返回不可用 | 保留待认领记录 |
| 额外组件 | 内置或外部 Hub | 无 |
| 适用场景 | SQLite 与高频 RPC | 支持并发写入的共享数据库 |

<ModuleConfigFields table="jobqueue" />

<ModuleConfigFields table="jobqueue_secret" />

配置要点：

- **内置模式（`embedded`）**：通过 `jobqueue_websocket_mode` 启用，从 `jobqueue_websocket_url` 解析监听地址，仅接受回环地址的 `ws` 连接。
- **外部模式（`external`）**：连接独立部署的 Hub，必须使用 `wss` 并配置共享令牌。
- **自动生成字段**：`jobqueue_node_id` 与 `jobqueue_websocket_token` 为空时，系统会在初始化前阶段（`pre-init`）自动生成并写回配置文件。

## 底层机制

### 节点身份与路由

每个进程同时拥有 2 个身份标识：

- `peer_id`：启动时生成，用于将请求定向发送至指定进程。
- `service`：固定服务组名称（例如 `Server`、`QQ`），同组节点竞争认领常规 RPC 请求，单次请求仅由一个节点处理。

节点生命周期状态依次为 `starting` → `ready` → `maintenance` → `draining` → `stopped`：

- `check_job_queue()` 注册实例并切换至 `ready`。节点每 15 秒刷新注册信息、每 10 秒核对注册表，超过 45 秒未刷新判定为离线。
- `core.alive.Alive` 为进程内路由缓存，仅复用注册表确认的记录。需要将同一业务键固定路由至同一实例时，可通过 `ServiceRoute` 按 Rendezvous Hash 从 `ready` 实例中选取目标。

### 数据表

<ModuleData tables="job_queues,job_queue_peers" />

`job_queues` 存储任务记录（目标、来源、操作、参数、状态、认领者与结果），`job_queue_peers` 维护节点注册表（角色、service、状态、能力、元数据与有效期）。

`database` 后端以 `pending` 条件原子认领任务（每轮上限 100 条），已完成任务的记录在调用方读取后删除，遗漏记录由后台定时任务每小时清理一次。

`websocket` 后端仅在内存中实时转发任务。

### 维护窗口与关闭

- 进入维护窗口后，节点停止认领新任务并等待已开始的任务完成，数据库热重载即在该窗口内执行。
- 关闭时，节点先广播 `draining`，等待正在执行的任务处理完毕后广播 `stopped`，并在会话与后台任务全部清理完毕后停止结果接收器。
- 轮询器异常退出时，节点会撤销注册并释放进程内等待对象。

## 相关文档

- JobQueue 在整体启动与关闭流程中的位置，参见[架构](architecture.md)。
- 适配器绑定 `PlatformAPI` 方法的实现方式，参见[适配器开发](adapter-development.md)。
- 维护窗口与数据库热重载的配合方式，参见[数据库](database.md#迁移与热重载)。
