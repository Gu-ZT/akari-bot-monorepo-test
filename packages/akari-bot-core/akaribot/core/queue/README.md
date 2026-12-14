# JobQueue 节点 RPC 与信号总线

Bot 与 Server 进程共用一套双向 RPC 与信号运行时。运行时根据配置加载完整的 JobQueue 后端，由同一后端统一提供节点注册表（Peer Registry）与消息传输能力，二者不得跨后端混用。当前支持 `database` 与 `websocket` 两种互斥后端。

进程内的 `Alive` 仅作为同步路由缓存，定期与节点注册表核对。未经当前后端确认的缓存记录均不视为在线实例。

## 组件与职责

| 文件 | 职责 |
| --- | --- |
| `contracts.py` | 声明固定的方法名称、调用签名、路由规则与默认超时时间 |
| `rpc.py` | 提供保留 Python 签名的调用代理、参数绑定与处理函数自动注册机制 |
| `codec.py` | 按声明类型执行编解码，并复用消息与会话对象的转换器 |
| `base.py` | 管理节点调用、结果关联、并发分发、信号广播分发与生命周期 |
| `backend.py` | 定义后端协议，并根据配置初始化相互匹配的节点注册表与传输层 |
| `transport.py` | 定义与传输方式无关的消息封装结构、批量投递结果与 `MessageTransport` 协议 |
| `peer.py` | 定义进程身份、目标选择、节点注册表协议与信号发送结果 |
| `database.py` | 实现基于数据库的节点注册表、任务传输、原子认领与实例失效后的任务状态结算 |
| `websocket.py` | 实现基于 `httpx-ws` 的客户端、ASGI Hub、连接鉴权、实时路由与反压控制 |
| `memory.py` | 提供不依赖对象关系映射（ORM）的后端接口测试实现，不作为生产配置选项 |
| `errors.py` | 定义支持跨进程识别的异常类型 |
| `client.py` | 解析平台上下文，自动绑定平台接口，并处理主动推送、私聊等平台逻辑 |
| `server.py` | 实现消息解析、事件分发、模块查询与 Hook 调用等服务端接口 |
| `reporting.py` | 提交配置指定的错误报告，并避免错误报告流程等待自身完成 |

数据库后端通过 `JobQueuePeersTable` 以 `peer_id` 为主键记录每个进程实例。`JobQueuesTable` 中的核心路由字段如下：

- `target_peer`：投递目标。
- `source_peer_id`：来源实例标识。
- `correlation_id`：请求与响应的关联标识。
- `message_kind`：消息类别。
- `expects_response`：是否需要返回响应。
- `claimed_by`：实际认领该任务的实例标识。

新增后端必须同时实现 `JobQueueBackend`、`PeerRegistry` 与 `MessageTransport` 接口。节点注册表负责实例注册、租约续期、在线实例发现与路由选择。传输层负责请求发送、响应回传、批量投递与本地放弃状态清理。

接收方通过 `respond(request, response)` 返回响应，由原始请求提供无状态传输所需的返回路由上下文。`abandon()` 仅通知后端调用方已停止等待并请求清理本地状态，远端已开始的执行不会因此撤销。

## 配置与后端选择

JobQueue 默认配置位于 `config/global/jobqueue.global.toml`，用户覆盖层保存在 `config/jobqueue.toml` 中，通过 `[jobqueue].jobqueue_backend` 选择后端实现（有效值为 `database` 与 `websocket`）。`[jobqueue_secret]` 配置表专门存放 WebSocket Hub 访问令牌等敏感配置。

同一逻辑集群内的所有进程必须使用相同后端，运行期间不支持热切换。配置为未知后端名称时，系统直接终止初始化。

WebSocket Hub 连接失败或鉴权失败时不会自动回退至 `database`，以免同一集群内出现两套互不连通的通信通道。

新生成的配置默认使用 `websocket`（推荐选项），已明确配置为 `database` 的实例保持原有设置，系统不会自动改写或静默切换。

守护进程检测到 JobQueue 使用 `database` 且主数据库为 SQLite 时，会在数据库初始化前输出一次非阻断警告，随后仍按当前配置启动。

两种生产后端的主要差异如下：

| 比较项 | `database` | `websocket` |
| --- | --- | --- |
| 部署要求 | 复用共享数据库，无需额外部署 Hub | 需要运行独立的 Hub，并维持各节点的长连接 |
| 投递特性 | 轮询数据库，未过期的队列记录可由稍后启动的目标实例认领 | 实时在线路由，不持久化离线任务或处理中的结果 |
| 资源与时延 | 轮询、写入与已完成记录的清理会增加数据库 CPU 与 I/O 负载，时延受轮询间隔影响 | 不产生数据库轮询负载，时延更低，但需要维护长连接、反压控制与 Hub 进程 |
| 适用范围 | 使用 MySQL 等支持并发写入的共享数据库，或可接受写锁竞争的低负载 SQLite 环境 | 默认推荐选项，适用于 SQLite、高频 RPC、信号广播与同类型多实例并行运行 |
| 故障边界 | 受共享数据库可用性与容量限制 | Hub 重启或连接中断会丢失内存中的节点连接信息与未完成的请求关联，远程部署还需要配置访问令牌与 TLS |

数据库后端与 WebSocket 后端均不提供精确一次（exactly-once）投递、无限期持久化或带副作用请求的自动重试。Hub 无法确定投递结果时返回 `unknown` 状态，由调用方控制后续处理。

即使 JobQueue 选择 `websocket`，业务模型与模块数据表仍可能需要初始化数据库连接，因此该配置项不作为全局数据库开关。

测试专用的 `InMemoryJobQueueBackend` 由同一测试集群内的多个节点共享 `InMemoryBroker`，用于在脱离数据库模型的环境下验证运行时逻辑。该实现仅限进程内测试使用，配置加载器不接受 `memory` 选项。

### SQLite 写锁边界

主数据库为 SQLite 时，`database` 后端与业务模型共用同一数据库文件。SQLite 即使启用预写日志（WAL）模式，同一时刻仍仅允许单个进程写入。WAL 模式主要提升读写并发能力，不会改变单写入进程的限制。

JobQueue 的任务投递、原子认领、节点心跳、结果回写与记录清理均会与业务写入竞争同一把写锁。以下措施用于降低锁冲突频率，但无法完全消除 `database is locked` 异常：

- 所有 SQLite 连接均先设置 30 秒 `busy_timeout` 再启用 WAL 模式，使并发启动期间的 WAL 初始化同样受等待超时保护。
- 任务认领始终使用带 `pending` 条件限制的原子更新，每轮最多扫描 100 条候选记录，避免任务积压时单轮全表扫描与长时间连续写入。
- 已完成任务的结果在调用方读取后立即删除，无需响应的任务在处理完毕时直接删除，因调用方异常退出而残留的已结束任务记录由后台定时任务清理。
- 节点失效时的状态更新与直接投递任务的状态结算放在同一事务中执行。该路径会略微延长写锁的持有时间，以确保节点状态与任务状态保持一致。

需要降低 SQLite 写锁竞争时，建议优先将 JobQueue 切换为 `websocket`，从而移除队列自身对 SQLite 的轮询与写入。

若必须使用 `database` 后端承载多进程高频写入，请改用 MySQL 等支持高并发写入的共享数据库。

## 实例身份、定位与发现

每个进程具有两层身份标识：

- `JobQueueBase.name`：每次进程启动时生成的唯一 `peer_id`。指定该标识投递的任务仅能由对应实例认领。进程 ID（PID）仅作为诊断信息随实例记录，不参与路由定位。
- `PeerIdentity.service`：固定的服务组名称（如 `Server` 或 `QQ`），同一服务组内的实例共同监听该标识。数据库后端通过原子 `claim()` 认领，WebSocket 后端由 Hub 集中选取目标，确保单次常规 RPC 仅分配给一个实例，实现任播（anycast）负载均衡。

`PeerSelector` 支持按实例、节点、角色、`service` 与 `capability` 的交集筛选目标节点，并可明确排除指定实例。

`node_id` 是可配置的部署节点标签。正常启动时，`pre_init` 会在创建 Hub、Bot 或 Server 子进程前检查 `[jobqueue].jobqueue_node_id`。

若该值未配置、仍为占位符或仅包含空白字符，系统会生成 UUID 并以原子操作写回配置文件，随后再继续启动。

共用同一配置目录的进程会读取相同的 `node_id` 且跨重启保持不变，每个进程实例仍由各自的 `peer_id` 唯一标识。系统仅从配置文件或明确传入的参数读取 `node_id`，不从主机名或宿主机环境中推导。

若需要按物理主机或部署单元分组筛选节点，可让相关进程共用配置文件，或在各自配置中设置相同且不包含敏感信息的 `jobqueue_node_id`。调用 `configure_peer()` 时明确传入的 `node_id` 优先级最高。

绕过守护进程直接启动单个节点且配置值为空时，运行时会为该进程生成临时 UUID，仅供单进程临时运行使用。配置值最长为 128 个字符，修改后需要重启相关进程才会更新至节点注册表。

同一 `service` 代表一组可相互替代并处理同类任务的实例。节点标签、PID、`capabilities` 与自定义 `metadata` 均独立存储，可在不改动 RPC 业务载荷的前提下扩展权重、分片或区域等路由条件。

不可相互替代的平台账号应配置不同的 `service`。若确需归入同一 `service`，必须在启用多实例前补充区分账号或分片的路由条件。

`check_job_queue()` 启动时依次以 `starting` 状态注册实例、启用实例定位、切换为 `ready`、读取完整的在线节点列表，并向在线实例广播 `peer.ready`。

运行期间，实例每 15 秒续期一次租约，每 10 秒与节点注册表核对一次完整的在线节点列表。正常关闭时，实例先广播 `peer.draining` 停止接收新任务，待执行中的任务清理完毕后再广播 `peer.stopped`。

异常退出的实例在 45 秒租约到期后判定为离线。租约续期状态直接写入节点注册表而非发往特定 Server，多个 Server 可从中读取一致的在线节点视图。

执行数据库热重载等维护操作时，实例将状态切换为 `maintenance` 并广播 `peer.maintenance`，暂时退出常规路由。数据库连接恢复后，实例重新注册为 `ready` 并广播 `peer.resumed`，避免维护期间接收新消息。

所有生命周期信号均必须由载荷对应的 `peer_id` 节点发出，且仅在信号状态与节点注册表当前记录一致时才更新本地缓存，防止延迟到达的旧信号覆盖最新状态。

若同一进程内的轮询器异常重启并以原 `peer_id` 重新获取有效租约，由节点注册表确认的新 `ready` 状态可正常覆盖本地的 `stopped` 缓存。

## WebSocket Hub 部署

WebSocket 后端由一个独立的 Hub 进程与若干节点长连接组成。Hub 独立于业务 Server，不执行模块逻辑，仅负责维护连接身份、节点在线状态、任播目标选择、逐实例信号分发与未完成响应的关联。

内置部署模式（`embedded`）下，守护进程先启动名为 `jobqueue-hub` 的独立子进程，确认监听端口就绪后再启动 Bot 与 Server。

关闭时守护进程先停止 Bot 与 Server，最后停止 Hub，确保退出阶段仍能正常传递响应与生命周期信号。

```toml
[jobqueue]
jobqueue_backend = "websocket"
jobqueue_websocket_mode = "embedded"
jobqueue_websocket_url = "ws://127.0.0.1:8765/jobqueue"
jobqueue_websocket_queue_size = 1000
jobqueue_websocket_max_message_bytes = 1048576
jobqueue_websocket_command_timeout = 10

[jobqueue_secret]
jobqueue_websocket_token = ""
```

`jobqueue_websocket_mode` 用于指定 Hub 的部署模式，`embedded` 表示由守护进程启动内置 Hub，`external` 表示各节点连接独立部署的外部 Hub。

部署模式严格以该配置项为准，不根据 URL 主机地址推断，避免本机独立部署的外部 Hub 被误判定为内置 Hub。

`jobqueue_websocket_url` 是 WebSocket 地址的唯一配置来源。`embedded` 模式下，Hub 的监听主机、端口与路径均从该 URL 解析，各节点也连接同一地址。`external` 模式下，该 URL 仅作为各节点的连接地址。

正常启动时，若 `jobqueue_websocket_token` 未配置、仍为占位符或仅包含空白字符，`pre_init` 会生成 256 位随机熵的 URL-safe 密钥并写回 `[jobqueue_secret]`，随后 Hub、Bot 与 Server 子进程均读取同一密钥。

清空该字段可在下次启动时轮换密钥，轮换后使用旧密钥的节点无法通过鉴权。

自动生成的密钥仅适用于共用同一配置目录的本机部署。连接外部 Hub 或跨多个独立配置目录部署时，必须将同一密钥同步配置至全部参与节点。

内置 Hub 不处理 TLS 加密，因此 `embedded` 模式仅接受回环地址的 `ws` 连接。连接非回环地址的外部 Hub 时，必须使用 `wss` 并配置共享访问令牌。生产环境建议通过反向代理处理 TLS 加密，并将 Hub 限制在受信任网络内。

`embedded` 模式仅使用单一地址，监听地址与客户端连接地址始终相同。

多节点部署、反向代理或其他需要区分监听地址与公开连接地址的场景，请使用 `external` 模式，由外部部署环境分别管理监听端点与公开连接地址。

Hub 在握手阶段将连接绑定至唯一的 `peer_id`，后续请求一律以该连接身份覆盖载荷中的 `source_peer_id`。重复使用同一 `peer_id` 建立连接、越权修改身份、非目标节点回传响应以及格式错误的协议帧均会被直接拒绝。

使用外部 Hub 时，请将 `jobqueue_websocket_mode` 设为 `external`，并确保所有节点配置相同的连接 URL 与访问令牌。

内置的 Hub 模块可通过 `uv run python -m akaribot.core.queue.websocket` 独立启动，启动主机上需要提供包含监听端点配置的配置文件。

独立启动的 Hub 以单节点模式运行，不支持自动发现或多 Hub 状态同步，同一逻辑集群在任一时刻必须连接至同一个 Hub。

WebSocket 后端采用实时非持久化传输。Hub 为每个节点维护有界发送队列并限制单帧字节数，目标发送队列已满时直接拒绝新投递。

控制命令发送超时按 `unknown` 状态处理，调用方不得自动重试带外部副作用的请求。

目标节点连接断开、主动注销或租约过期时，Hub 立即将发往该节点的未完成直接投递请求标记为 `unavailable`。来源节点连接断开时，Hub 立即清理对应的响应关联记录。

超过请求截止时间（deadline）的关联状态会被及时释放，并向仍在线的调用方返回超时错误（远端已开始的副作用不会因此撤销）。

Hub 重启会清空内存中的全部节点记录与未完成请求，所有节点必须重新连接并注册。

## RPC 调用

```python
from akaribot.core.queue.contracts import PlatformAPI, ServerAPI

# 等待远端执行完成。成功时返回签名声明的值，失败时抛出 RpcError 子类。
message_ids = await PlatformAPI.send_message(session_info, message, quote=False)
modules = await ServerAPI.get_modules_list()
await PlatformAPI.restrict_member(session_info, user_id, duration=60)

# 仅等待当前后端接受投递并返回任务 ID，不表示任务已送达或执行成功。
task_id = await PlatformAPI.post_message.submit(session_info, message, module_name)
await ServerAPI.receive_event.submit(event_info)

# 调用选项不占用业务函数的参数名称，也不会改变其返回类型。
modules = await ServerAPI.get_modules_list.with_timeout(10)()
```

同一 `service` 下的多个节点竞争认领常规 RPC 请求。需要将同一业务键固定路由至同一实例的调用，可使用 `ServiceRoute` 指定 `service`、角色与路由键。

投递任务前，运行时先查询节点注册表，通过 Rendezvous Hash 从 `ready` 实例中固定选取目标。

因此即使本地 `Alive` 缓存尚未收到 `draining` 信号，新任务也不会继续投递至正在关闭的实例。路由查询耗时计入 RPC 请求的截止时间。

未找到匹配的在线实例时，数据库后端可将任务保留在 `service` 任播队列中，等待稍后启动的目标实例认领。WebSocket 后端不保留离线任务，直接返回 `unavailable`。

数据库后端允许客户端在 Server 启动前先将任务暂存于 `service` 队列，无离线持久化能力的后端则直接返回 `unavailable`。Server 发往离线客户端的主动平台操作始终立即返回失败结果，避免产生长期无人认领的平台任务。

入站 `SessionInfo` 额外记录 `owner_peer_id`，撤回消息、释放上下文、添加表情回应等依赖平台 SDK 上下文的操作会直接投递至最初接收该消息的客户端实例。

Server 创建的主动会话不设置 `owner_peer_id`，按场景键在对应 `service` 内固定路由。

## 信号广播

广播信号在队列中按目标实例分别存储，不采用多接收节点竞争认领单条共享记录的模式。发送方先通过 `PeerSelector` 获取发送时刻符合条件的 `ready` 实例快照，再为每个目标实例分别创建一条直接投递记录。

同一批次的投递共享相同的 `event_id`，同时各自拥有独立的任务 ID、认领者、完成状态与确认响应（ACK）。单个目标实例执行失败不会影响其他目标实例接收和确认同一信号。

```python
from akaribot.core.queue.peer import PeerSelector
from akaribot.core.queue.rpc import signal


@signal("cache.invalidate", timeout=30)
async def invalidate_cache(version: int) -> None: ...


@invalidate_cache.bind(JobQueueServer)
async def invalidate_server_cache(version: int) -> None:
    ...


# 仅确认当前后端已经明确接受的目标投递。
receipt = await invalidate_cache.emit(PeerSelector.role("server"), version=8)

# 等待各目标处理完成，并按 peer_id 汇总 ACK 或错误。
report = await invalidate_cache.gather(PeerSelector.service("Server"), version=8)
```

`.emit()` 仅投递信号而不等待响应，数据库后端在各目标实例处理完毕后直接删除对应记录。`.gather()` 等待各目标实例逐一返回 ACK，数据库中的已完成任务结果在发起方读取后立即删除。

批量发送允许后端逐项返回 `accepted`、`rejected` 与 `unknown` 状态。`SignalReceipt` 仅将明确接收的投递归入 `deliveries`，被拒绝的节点与状态未知的节点分别归入 `errors` 与 `unknown`。回执中的任务 ID 仅用于关联当次投递，后端不会持久保留。

同一信号可在单个进程内注册多个本地订阅函数。业务代码应优先声明带类型注解的 `SignalMethod`，底层也可直接调用 `JobQueueBase.emit_signal()` 或 `JobQueueBase.gather_signal()`。接收方可通过 `current_request` 或 `on_signal` 提供的 `SignalContext` 读取由连接校验的 `source_peer_id`。

信号处理函数必须具备幂等性。用于同步配置、模块状态或其他带版本数据的信号应携带 `version` 或 `epoch`，并以持久化数据为最终依据，不得仅靠信号维持状态一致。

## 多实例支持范围与约束

JobQueue 层支持同一 `service` 下多个客户端或 Server 的注册、发现、实例直接投递、固定分流与广播快照。

当前守护进程与配置系统对每类进程仅启动单个实例，多 Server 并行运行受以下上层机制限制：

- 定时调度器（Scheduler）等单次执行后台任务尚未接入主节点选举（Leader Election）或分布式去重机制。
- 模块加载、卸载与热重载等控制操作按单 Server 执行设计，未向多 Server 逐实例分发或通过共享版本号（`epoch`）核对并同步状态。
- 进程内的交互等待会话与临时状态保存在单个 Server 内存中，实例故障后不支持跨进程迁移。
- 多进程并发读写需要搭配 MySQL 等支持高并发写入的共享数据库，SQLite 在高频写入下会产生写锁竞争。
- 队列仅保证单次任务原子认领，不提供精确一次投递语义，带外部副作用的处理函数需要自行通过幂等键去重。

同类型客户端并行运行时，JobQueue 可将入站会话的后续操作定向发回原实例，并在同一 `service` 内固定分流主动任务。

若多个客户端实例连接同一平台账号，平台 SDK 入口处的重复接收处理、分片租约或主备接管需要由适配器层实现。JobQueue 仅负责分流已进入系统的任务。

信号广播仅投递给发送时刻在线的实例，不支持历史事件重放。

离线期间变更的状态必须写入持久化存储，由节点在启动后根据 `version` 或 `epoch` 主动核对并同步状态，信号仅用于缩短在线实例获知状态变化的延迟。

常规模块通过 `MessageSession` 的封装方法完成跨进程交互。成员管理接口根据 `wait` 参数选择常规等待调用或 `.submit()`，`wait=True` 时执行成功返回 `None`，执行失败直接抛出异常。

消息发送接口返回消息 ID 列表，空列表表示平台未完成发送。

`client_init()` 与 Server 的 `main()` 会在启动时明确绑定当前进程的默认节点。导入共享接口定义时仅加载方法签名与类型声明，进程角色、Server 处理函数与平台 SDK 均在对应进程启动时按需初始化。

处理请求期间，运行时通过 `ContextVar` 识别当前节点，嵌套的反向调用继续复用同一结果接收器。测试代码可通过 `method.using(TestPeer)` 明确指定调用节点。

## 扩展接口

常规平台操作应先在 `ContextManager` 中声明方法并由各适配器实现，随后在 `PlatformAPI` 中导出：

```python
new_capability = context_method(ContextManager.new_capability)
```

接口签名直接提取自 `ContextManager`，接收方自动解析上下文并转发调用，无需额外编写 Server 调用封装、参数字典或客户端处理函数。

同步的上下文保持与释放（`hold` / `release`）方法同样通过该机制导出，跨进程调用均可使用 `await` 等待结果。

服务端操作应在 `ServerAPI` 中声明带完整类型注解的方法，并在 `server.py` 中绑定实现函数：

```python
# contracts.py / ServerAPI
@staticmethod
@remote("server.example", timeout=30)
async def example(name: str, enabled: bool = True) -> list[str]: ...

# server.py
@ServerAPI.example.bind(JobQueueServer)
async def example(name: str, enabled: bool = True) -> list[str]:
    return [name] if enabled else []
```

实现函数接收带类型的参数并直接返回业务结果。若参数名称、参数种类或默认值与接口声明不一致，或者同一方法被重复绑定，注册操作会在启动阶段直接抛出异常。

运行时在请求发送前与接收后分别执行参数绑定与编解码校验。

接口参数不得使用 `*args`，需要动态扩展参数时请使用带类型注解的 `**kwargs`。

动态 Hook 的参数与返回值支持 JSON 基础类型、列表、字符串键字典，以及已注册的消息、会话、事件与能力对象。

字典按整体结构编码以避免与内部类型标记冲突，未注册的 Python 对象会被直接拒绝（不使用 `pickle`、动态导入或反射机制跨进程传递）。

## 错误、超时与关闭语义

- `RpcRemoteError` 保留远端异常类型，所有 RPC 异常均包含方法名称、目标与请求 ID。等待型调用的异常还会保留远端执行的调用栈，并在末尾附加请求来源、节点与发起进程的调用栈（`.traceback` 为合并后的完整诊断文本，`.remote_traceback` 保留远端原始片段）。
- `.submit()` 与错误信号虽不等待响应，仍会携带相同的调用上下文，便于接收方定位发起位置。
- `RpcMethodNotFoundError`、`RpcUnavailableError`、`RpcTimeoutError`、`RpcCancelledError` 与 `RpcProtocolError` 分别对应方法未注册、目标不可达、等待超时、远端任务取消与协议格式错误。
- `None`、`False`、空列表与空字典均属于有效的成功返回值，不判定为错误状态。
- 查询与信号的默认超时时间为 30 秒，常规操作为 120 秒，消息处理、消息发送与耗时操作最长为 7200 秒。每个请求拥有独立的截止时间，不继承已过期的父请求截止时间，确保 `finally` 块中的资源释放操作仍能正常执行。
- 超时时间与截止时间必须为正的有限数值（布尔值虽为 Python `int` 子类，仍会被明确拒绝）。运行时同样会校验响应错误代码等协议字段的类型，并将格式异常的数据统一转换为 `RpcProtocolError`，避免向外泄漏底层类型异常。
- 调用方取消等待时会触发后端的 `abandon()` 清理本地与尚未发出的传输状态，远端已开始的处理仍受该请求自身截止时间约束，其最终完成状态不再回传给调用方。
- 投递操作若在后端接收消息后才抛出取消或连接异常，等待型调用将其按投递结果未知处理，并按预先生成的任务 ID 尝试清理本地关联状态（远端已触发的外部副作用保持原状）。
- 数据库后端的原子认领与 WebSocket Hub 的集中目标选择可确保单次投递不会同时分配给多个接收节点，但二者均不提供严格的先进先出（FIFO）顺序或精确一次投递保证。
- 若远端已完成外部副作用而响应在传输中丢失，调用方无法获知最终执行结果，因此发送消息、禁止发言等带副作用的操作超时后不得自动重试。
- `.submit()` 与 `.emit()` 不等待远端结果，数据库后端在处理函数执行完毕后直接删除任务记录。等待型 RPC 与 `.gather()` 则在发起方读取已完成任务的结果后立即删除记录。已结束的任务记录不作为审计日志保留。
- 数据库后端将已完成任务的结果读入内存后，若随后的删除操作发生临时故障，系统优先返回有效结果并记录清理异常，避免结果接收器退出或将成功调用误报为 `unavailable`。未删除的已结束任务记录由后台定时任务回收。
- 调用方异常退出可能残留未读取的已完成任务结果，后台定时清理通过 `(status, timestamp)` 索引控制扫描开销。WebSocket Hub 不持久化已完成任务的结果，来源连接关闭后直接释放内存中的关联状态。
- 队列轮询与请求处理函数并发运行，处理函数内部发起反向调用并等待时不会阻塞结果接收。
- 进入维护状态后，实例停止认领新请求并继续接收已发出请求的结果，待执行中的处理函数全部结束后再执行需要排他资源的维护操作（如数据库热重载在此阶段排他占用数据库连接）。
- 同一协程任务可重入维护窗口，不同任务发起的维护窗口按实例串行执行，避免不可重入锁引发死锁，同时防止节点注册表恢复 `ready` 状态后仍有滞后的维护操作继续运行。
- 停机过程中，结果接收器持续运行至会话与后台任务全部清理完毕，随后才停止接收并关闭 JobQueue 后端。
- 队列轮询器异常退出时，实例立即撤销节点注册表中的记录并唤醒本地等待对象，避免停留在可路由却无法收发任务的状态。客户端监控器在清理完成后可重新启动轮询器，Server 则将异常向上抛出至进程监控逻辑。
- 实例正常退出或租约到期时，发往该实例的未完成直接投递任务统一标记为 `unavailable`（实例状态更新与直接投递任务的状态结算在同一数据库事务内完成）。数据库中尚未被认领的 `service` 任播任务予以保留，可继续由同组其他在线实例认领。
- WebSocket 请求由 Hub 选定目标节点后即转为实例直接投递，目标连接断开后不再重新分配给其他节点，避免同一请求被重复执行。
- 消息入站入口必须等待 Server 处理完毕后再释放客户端的平台 SDK 上下文，不得改用 `.submit()`。

## 协议升级与验证

协议 v2 为不兼容升级。数据库从 v4 迁移至 v5 时会直接删除原有的 `job_queues` 数据表，并按当前 ORM 模型重新创建 `job_queues` 与 `job_queue_peers` 数据表，原有待认领、执行中与已结束的任务记录均不保留。

新旧协议请求不得混用。升级前必须先停止全部 Bot 与 Server 进程，待数据库迁移完成后再统一启动。

遇到未知版本或旧版协议帧时，接收方直接返回协议错误，不会将其解析为新版业务参数。

机器人整体重启期间，队列中未完成的请求不予保留。单个 Server 实例退出时不会清空全局队列数据表，避免影响同一 `service` 下其他实例正在处理或等待认领的任务。

相关测试用例如下，执行时必须设置 `CI=1` 与 `PYTHONIOENCODING=UTF-8`：

- `tests/unit/test_rpc_contracts.py`：验证调用签名、默认值、业务对象 JSON 往返转换与平台接口自动绑定。
- `tests/unit/test_jobqueue_backend.py`：验证后端整体初始化、配置选择、生命周期管理以及连接失败时不静默切换后端的约束。
- `tests/unit/test_jobqueue_memory_backend.py`：在脱离 JobQueue ORM 数据表的内存后端上验证 RPC、信号广播与节点失效通知。
- `tests/unit/test_jobqueue_websocket_backend.py`：通过本地回环连接与独立进程验证 WebSocket 鉴权、节点发现、任播路由、逐实例信号、双向 RPC、反向调用与连接中断处理。
- `tests/unit/test_jobqueue_daemon.py`：验证内置 Hub 的启动就绪等待机制、外部 Hub 与数据库模式、启动失败清理以及 Bot、Server、Hub 的按序关闭。
- `tests/unit/test_rpc_transport.py`：验证真实数据库往返通信、异常传递、请求取消、超时清理、维护窗口与停机流程。
- `tests/unit/test_rpc_process.py`：通过两个独立 Python 进程与临时 SQLite 数据库验证并发反向调用。
- `tests/unit/test_queue_lifecycle.py`：验证原子认领、结果读取后删除、无响应任务自动清理与运行中任务回收。
- `tests/unit/test_peer_signals.py`：验证在线实例发现、同 `service` 任播、逐实例分发、ACK 汇总与租约到期处理。
- 会话、平台事件、客户端关闭、主动推送、数据库热重载与验证码相关用例覆盖上层调用链路。

例如：

```bash
CI=1 PYTHONIOENCODING=UTF-8 uv run --no-sync python tests/run_one.py tests/unit/test_rpc_process.py
```
