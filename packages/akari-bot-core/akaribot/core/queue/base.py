"""对称式 RPC 运行时主干。编解码由接口约定负责，传输与投递由后端实现。"""

from __future__ import annotations

import asyncio
import math
import time
import traceback
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from uuid import uuid4

from akaribot.core.constants import QueueAlreadyRunning
from akaribot.core.logger import Logger
from akaribot.core.queue.backend import JobQueueBackend, create_jobqueue_backend
from akaribot.core.queue.errors import (
    RpcCancelledError,
    RpcError,
    RpcMethodNotFoundError,
    RpcProtocolError,
    RpcRemoteError,
    RpcTimeoutError,
)
from akaribot.core.queue.maintenance import MaintenanceMixin, QueueDrainTimeout
from akaribot.core.queue.peer import PeerIdentity, PeerRegistry, ServiceRoute
from akaribot.core.queue.peer_registry import PeerLifecycleMixin
from akaribot.core.queue.signals import SignalHandler, SignalMixin
from akaribot.core.queue.traceback_utils import (
    TracebackMixin,
    _RPC_CALLER_TRACEBACK_MARKER,
    _RPC_CONTEXT_MARKER,
    current_request,
)
from akaribot.core.queue.transport import (
    BatchSendResult,
    DEFAULT_TIMEOUT_SECONDS,
    JsonValue,
    MAX_RPC_TRACEBACK_LENGTH,
    MessageTransport,
    PROTOCOL_VERSION,
    RpcRequest,
    RpcResponse,
    validate_json_value,
)

current_peer: ContextVar[type[JobQueueBase] | None] = ContextVar("rpc_current_peer", default=None)
type Handler = Callable[[JsonValue], Awaitable[JsonValue]]

__all__ = [
    "Handler",
    "JobQueueBase",
    "QueueDrainTimeout",
    "SignalHandler",
    "_RPC_CALLER_TRACEBACK_MARKER",
    "_RPC_CONTEXT_MARKER",
    "current_peer",
    "current_request",
]


class _JobQueueMeta(type):
    def __getattr__(cls, name: str):
        if name not in ("backend", "registry", "transport"):
            raise AttributeError(f"type object {cls.__name__!r} has no attribute {name!r}")
        if cls.__name__ == "JobQueueBase" and cls.__module__ == __name__:
            if name == "backend":
                return None
            raise AttributeError(f"type object {cls.__name__!r} has no attribute {name!r}")
        backend = cls.__dict__.get("backend")
        if backend is None:
            backend = create_jobqueue_backend("database")
            cls.backend = backend
        if "registry" not in cls.__dict__:
            cls.registry = backend.registry
        if "transport" not in cls.__dict__:
            cls.transport = backend.transport
        return cls.__dict__[name]


class JobQueueBase(TracebackMixin, SignalMixin, MaintenanceMixin, PeerLifecycleMixin, metaclass=_JobQueueMeta):
    """对称式跨进程 RPC 节点基类，组合调用、信号、维护窗口与节点注册生命周期。"""

    name = "Internal|" + str(uuid4())
    _auto_peer_id = True
    TASK_TIMEOUT_SECONDS = DEFAULT_TIMEOUT_SECONDS
    # 在后台独立执行任务清理，避免数据库锁或连接断开的后端在 RPC 结束后持续阻塞调用方与停机流程。
    ABANDON_TIMEOUT_SECONDS = 5.0
    SHUTDOWN_POLL_LOCK_TIMEOUT_SECONDS = 5.0
    SHUTDOWN_OPERATION_TIMEOUT_SECONDS = 1.0
    MAINTENANCE_POLL_LOCK_TIMEOUT_SECONDS = 5.0
    MAINTENANCE_OPERATION_TIMEOUT_SECONDS = 15.0
    MAINTENANCE_DRAIN_POLL_SECONDS = 0.05
    POLL_INTERVAL_SECONDS = 0.1
    backend: JobQueueBackend | None
    registry: PeerRegistry
    transport: MessageTransport
    handlers: dict[str, Handler] = {}
    signal_handlers: dict[str, list[SignalHandler]] = {}
    identity: PeerIdentity | None = None
    _pending: dict[str, asyncio.Future[RpcResponse]] = {}
    _process_tasks: set[asyncio.Task[None]] = set()
    _cleanup_tasks: set[asyncio.Task[None]] = set()
    pause_event = asyncio.Event()
    pause_event.set()
    _poll_lock = asyncio.Lock()
    _maintenance_lock = asyncio.Lock()
    _poller_task: asyncio.Task | None = None
    _ready_event = asyncio.Event()
    _registered = False
    _maintenance_active = False
    _maintenance_owner: asyncio.Task | None = None
    _maintenance_exclusive_owner: asyncio.Task | None = None
    _maintenance_waiters: set[asyncio.Task] = set()
    is_running = False
    _shutting_down = False
    HEARTBEAT_INTERVAL_SECONDS = 15
    RECONCILE_INTERVAL_SECONDS = 10
    _next_heartbeat = 0.0
    _next_reconcile = 0.0

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        cls.handlers = dict(cls.handlers)
        cls.signal_handlers = {name: list(handlers) for name, handlers in cls.signal_handlers.items()}
        cls.identity = None
        cls._pending = {}
        cls._process_tasks = set()
        cls._cleanup_tasks = set()
        cls.pause_event = asyncio.Event()
        cls.pause_event.set()
        cls._poll_lock = asyncio.Lock()
        cls._maintenance_lock = asyncio.Lock()
        cls._poller_task = None
        cls._ready_event = asyncio.Event()
        cls._registered = False
        cls._maintenance_active = False
        cls._maintenance_owner = None
        cls._maintenance_exclusive_owner = None
        cls._maintenance_waiters = set()
        cls.is_running = False
        cls._shutting_down = False
        cls._next_heartbeat = 0.0
        cls._next_reconcile = 0.0
        cls._auto_peer_id = "name" not in cls.__dict__
        if cls._auto_peer_id:
            cls.name = "Internal|" + str(uuid4())
        # 未指定后端时延迟至首次读取再创建默认 database 后端，避免客户端导入阶段加载 ORM 依赖。
        if "backend" in cls.__dict__:
            if cls.backend is None:
                raise TypeError("JobQueue subclasses must configure a complete backend")
            cls.registry = cls.backend.registry
            cls.transport = cls.backend.transport

    @classmethod
    def configure_backend(cls, backend: JobQueueBackend) -> None:
        """在节点启动前配置一套内部一致的后端实现（包含节点注册表与消息传输层）。"""
        if cls.is_running:
            raise RuntimeError("Cannot reconfigure a running JobQueue backend")
        if cls._registered:
            raise RuntimeError("Cannot reconfigure a registered JobQueue backend before stopping it")
        if not getattr(backend, "name", None):
            raise TypeError("JobQueue backend must declare a nonempty name")
        if not hasattr(backend, "registry") or not hasattr(backend, "transport"):
            raise TypeError("JobQueue backend must provide both registry and transport")
        cls.backend = backend
        cls.registry = backend.registry
        cls.transport = backend.transport

    @classmethod
    def register(cls, name: str, handler: Handler | None = None):
        """绑定远程调用方法，拒绝重复注册。"""

        def bind(func: Handler):
            if name in cls.handlers:
                raise ValueError(f"RPC method already registered on {cls.__name__}: {name}")
            cls.handlers[name] = func
            return func

        return bind(handler) if handler is not None else bind

    @classmethod
    def _request_duration(cls, timeout: float | None) -> float:
        limit = cls.TASK_TIMEOUT_SECONDS
        if isinstance(limit, bool) or not isinstance(limit, (int, float)) or not math.isfinite(limit) or limit <= 0:
            raise ValueError("JobQueue TASK_TIMEOUT_SECONDS must be a positive finite number.")
        if timeout is None:
            return float(limit)
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("RPC timeout must be a positive finite number.")
        return min(float(timeout), float(limit))

    @staticmethod
    def _target_label(target: str | ServiceRoute) -> str:
        return target.service if isinstance(target, ServiceRoute) else target

    @classmethod
    def _request(
        cls,
        target: str,
        method: str,
        payload: JsonValue,
        timeout: float | None,
        *,
        message_kind: str = "rpc",
        correlation_id: str | None = None,
        expects_response: bool = True,
        task_id: str | None = None,
        deadline: float | None = None,
        caller_traceback: str | None = None,
    ) -> RpcRequest:
        task_id = task_id or str(uuid4())
        try:
            cls.validate_target(target)
        except RpcError as exc:
            exc.method, exc.target, exc.task_id = method, target, task_id
            raise
        if not isinstance(method, str) or not method:
            raise ValueError("RPC method must be a nonempty string.")
        if len(method) > 512:
            raise ValueError("RPC method must be no longer than 512 characters.")
        if len(target) > 512:
            raise ValueError("RPC destination must be no longer than 512 characters.")
        if message_kind not in ("rpc", "signal"):
            raise ValueError("RPC message kind must be rpc or signal.")
        if not isinstance(expects_response, bool):
            raise TypeError("RPC expects_response must be a boolean.")
        if caller_traceback is not None and (
            not isinstance(caller_traceback, str) or len(caller_traceback) > MAX_RPC_TRACEBACK_LENGTH
        ):
            raise ValueError("RPC caller traceback must be a string within the protocol size limit.")
        duration = cls._request_duration(timeout)
        validate_json_value(payload)
        deadline = time.time() + duration if deadline is None else deadline
        if isinstance(deadline, bool) or not isinstance(deadline, (int, float)) or not math.isfinite(deadline):
            raise ValueError("RPC deadline must be a finite timestamp.")
        return RpcRequest(
            task_id,
            target,
            method,
            payload,
            deadline,
            source_peer_id=cls.name,
            correlation_id=correlation_id,
            message_kind=message_kind,
            expects_response=expects_response,
            caller_traceback=caller_traceback,
        )

    @staticmethod
    def _validate_batch_result(requests: list[RpcRequest], result: BatchSendResult) -> None:
        if not isinstance(result, BatchSendResult):
            raise RpcProtocolError("Transport returned an invalid batch delivery result.")
        expected = {request.task_id for request in requests}
        if len(expected) != len(requests):
            raise RpcProtocolError("Transport batch contains duplicate task IDs.")
        reported = set(result.accepted) | result.rejected.keys() | set(result.unknown)
        if reported != expected:
            raise RpcProtocolError("Transport batch delivery result does not cover exactly the submitted requests.")

    @classmethod
    async def _abandon_with_timeout(cls, task_ids: list[str]) -> None:
        if not task_ids:
            return
        abandon_task = asyncio.create_task(cls.transport.abandon(task_ids))
        cls._cleanup_tasks.add(abandon_task)
        try:
            done, _ = await asyncio.wait((abandon_task,), timeout=cls.ABANDON_TIMEOUT_SECONDS)
        except asyncio.CancelledError:
            abandon_task.add_done_callback(cls._abandon_task_done)
            raise
        if not done:
            abandon_task.add_done_callback(cls._abandon_task_done)
            Logger.error(f"Timed out cleaning up {len(task_ids)} abandoned JobQueue delivery(ies).")
            return
        abandon_task.result()

    @classmethod
    def _abandon_task_done(cls, task: asyncio.Task) -> None:
        cls._cleanup_tasks.discard(task)
        if task.cancelled():
            return
        try:
            task.result()
        except Exception:
            Logger.exception("Abandoned JobQueue delivery cleanup failed after cancellation.")

    @classmethod
    async def call(
        cls,
        target: str | ServiceRoute,
        method: str,
        payload: JsonValue,
        *,
        timeout: float | None = None,
    ) -> JsonValue:
        """发送 RPC 请求并等待远端返回结果。"""
        task_id = str(uuid4())
        deadline = time.time() + cls._request_duration(timeout)
        resolved_target = cls._target_label(target)
        caller_traceback = cls._capture_caller_traceback()
        future = None
        response_received = False
        try:
            async with asyncio.timeout(max(0, deadline - time.time())):
                resolved_target = await cls.resolve_target(target)
                request = cls._request(
                    resolved_target,
                    method,
                    payload,
                    timeout,
                    task_id=task_id,
                    deadline=deadline,
                    caller_traceback=caller_traceback,
                )
                future = asyncio.get_running_loop().create_future()
                cls._pending[request.task_id] = future
                await cls.ensure_target_available(
                    resolved_target,
                    target if isinstance(target, ServiceRoute) else None,
                )
                await cls.transport.send(request)
                response = await future
                response_received = True
            return cls._decode_response(request, response)
        except RpcError as exc:
            raise cls._annotate_error(
                exc,
                method=method,
                target=resolved_target,
                task_id=task_id,
                caller_traceback=caller_traceback,
            )
        except TimeoutError as exc:
            error = RpcTimeoutError(
                f"RPC {method} on {resolved_target} exceeded its deadline; remote completion is unknown.",
            )
            raise cls._annotate_error(
                error,
                method=method,
                target=resolved_target,
                task_id=task_id,
                caller_traceback=caller_traceback,
            ) from exc
        finally:
            cls._pending.pop(task_id, None)
            if future is not None and not future.done():
                future.cancel()
            # send() 可能在数据已提交后才因取消或连接异常返回。若已在当前进程建立等待对象，则按投递结果未知处理并
            # 尝试清理该任务，清理不存在的任务不会产生副作用。
            if future is not None and not response_received:
                try:
                    await cls._abandon_with_timeout([task_id])
                except Exception:
                    Logger.exception(f"Failed to clean up abandoned RPC {task_id}.")

    @classmethod
    async def submit(
        cls,
        target: str | ServiceRoute,
        method: str,
        payload: JsonValue,
        *,
        timeout: float | None = None,
    ) -> str:
        """提交无需响应的异步 RPC 任务并返回已受理的任务标识。"""
        task_id = str(uuid4())
        deadline = time.time() + cls._request_duration(timeout)
        resolved_target = cls._target_label(target)
        caller_traceback = cls._capture_caller_traceback()
        try:
            async with asyncio.timeout(max(0, deadline - time.time())):
                resolved_target = await cls.resolve_target(target)
                request = cls._request(
                    resolved_target,
                    method,
                    payload,
                    timeout,
                    expects_response=False,
                    task_id=task_id,
                    deadline=deadline,
                    caller_traceback=caller_traceback,
                )
                await cls.ensure_target_available(
                    resolved_target,
                    target if isinstance(target, ServiceRoute) else None,
                )
                await cls.transport.send(request)
        except RpcError as exc:
            raise cls._annotate_error(
                exc,
                method=method,
                target=resolved_target,
                task_id=task_id,
                caller_traceback=caller_traceback,
            )
        except TimeoutError as exc:
            error = RpcTimeoutError(f"RPC submission {method} exceeded its deadline; acceptance is unknown.")
            raise cls._annotate_error(
                error,
                method=method,
                target=resolved_target,
                task_id=task_id,
                caller_traceback=caller_traceback,
            ) from exc
        return task_id

    @classmethod
    async def report_error(cls, method: str, details: str) -> None:
        """上报 RPC 执行异常，子类可重写以异步投递错误通知。"""
        Logger.error(f"RPC {method} failed:\n{details}")

    @classmethod
    async def _process_task(cls, request: RpcRequest) -> None:
        peer_token = current_peer.set(cls)
        request_token = current_request.set(request)
        try:
            if request.version != PROTOCOL_VERSION:
                raise RpcProtocolError(f"Unsupported RPC protocol version: {request.version}.")
            if not isinstance(request.expects_response, bool):
                raise RpcProtocolError("Invalid RPC response expectation flag.")
            if request.caller_traceback is not None and (
                not isinstance(request.caller_traceback, str)
                or len(request.caller_traceback) > MAX_RPC_TRACEBACK_LENGTH
            ):
                raise RpcProtocolError("Invalid RPC caller traceback.")
            if (
                isinstance(request.deadline, bool)
                or not isinstance(request.deadline, (int, float))
                or not math.isfinite(request.deadline)
            ):
                raise RpcProtocolError("Invalid RPC deadline.")
            remaining = min(request.deadline - time.time(), cls._request_duration(None))
            if remaining <= 0:
                raise RpcTimeoutError("Request expired before execution.")
            deadline_scope = asyncio.timeout(remaining)
            try:
                async with deadline_scope:
                    if request.message_kind == "signal":
                        value = await cls._dispatch_signal(request)
                    elif request.message_kind == "rpc":
                        handler = cls.handlers.get(request.method)
                        if handler is None:
                            raise RpcMethodNotFoundError(f"RPC method is not registered: {request.method}.")
                        value = await handler(request.payload)
                    else:
                        raise RpcProtocolError(f"Unsupported message kind: {request.message_kind}.")
                    validate_json_value(value)
            except TimeoutError as exc:
                if deadline_scope.expired():
                    raise RpcTimeoutError("Remote handler exceeded its deadline.") from exc
                raise
            await cls.transport.respond(
                request,
                RpcResponse(request.task_id, "done", {"rpc": PROTOCOL_VERSION, "value": value}),
            )
        except asyncio.CancelledError:
            details = cls._format_error_details(request, traceback.format_exc())
            try:
                await asyncio.shield(
                    cls._finish_error(
                        request,
                        RpcCancelledError("Remote handler was cancelled."),
                        traceback_details=details,
                    )
                )
            except Exception:
                Logger.exception(f"Failed to record cancelled RPC {request.task_id}.")
            raise
        except RpcError as exc:
            details = cls._format_error_details(request, traceback.format_exc())
            warning = f"RPC {request.method} ({request.task_id}) failed [{exc.code}]: {exc}"
            if not request.expects_response:
                warning += f"\n{details}"
            Logger.warning(warning)
            await cls._finish_error(request, exc, traceback_details=details)
        except Exception as exc:
            details = cls._format_error_details(request, traceback.format_exc())
            await cls._finish_error(request, RpcRemoteError(str(exc)), type(exc).__name__, details)
            try:
                await cls.report_error(request.method, details)
            except Exception:
                Logger.exception(f"Failed to report RPC error for {request.method}.")
        finally:
            current_request.reset(request_token)
            current_peer.reset(peer_token)

    @classmethod
    def _process_task_done(cls, task: asyncio.Task[None]) -> None:
        cls._process_tasks.discard(task)
        try:
            task.result()
        except asyncio.CancelledError:
            pass
        except Exception:
            Logger.exception(f"Unhandled {cls.__name__} RPC task failure.")

    @classmethod
    async def _check_queue(cls, target: str | None = None, claim_new: bool = True):
        if cls._pending:
            for response in await cls.transport.consume_responses(list(cls._pending)):
                future = cls._pending.get(response.task_id)
                if future is not None and not future.done():
                    future.set_result(response)
        if not claim_new:
            return
        targets = [cls.name]
        if target:
            targets.append(target)
        elif cls.identity is not None:
            targets.append(cls.identity.service)
        for request in await cls.transport.receive(list(dict.fromkeys(targets)), cls.name):
            task = asyncio.create_task(
                cls._process_task(request), name=f"{request.message_kind}:{request.method}:{request.task_id}"
            )
            cls._process_tasks.add(task)
            task.add_done_callback(cls._process_task_done)

    @classmethod
    async def check_job_queue(cls, target: str | None = None):
        """启动当前节点的结果读取与任务派发主循环。"""
        if cls.is_running:
            raise QueueAlreadyRunning
        current = asyncio.current_task()
        cls._poller_task = current
        cls.is_running = True
        graceful_stop = False
        backend_started = False
        backend = cls.backend
        if backend is None:
            cls.is_running = False
            raise RuntimeError("JobQueue backend has not been configured")
        try:
            await backend.start(cls.identity)
            backend_started = True
            await cls._start_peer()
            while True:
                async with cls._poll_lock:
                    await cls._check_queue(target, claim_new=cls.pause_event.is_set())
                    await cls._maintain_peer()
                wait_for_activity = getattr(cls.transport, "wait_for_activity", None)
                if wait_for_activity is not None:
                    await wait_for_activity(
                        cls.POLL_INTERVAL_SECONDS,
                        include_requests=cls.pause_event.is_set(),
                        pending_task_ids=cls._pending,
                    )
                else:
                    await asyncio.sleep(cls.POLL_INTERVAL_SECONDS)
        except asyncio.CancelledError:
            graceful_stop = True
            raise
        finally:
            if graceful_stop or cls._shutting_down or cls._registered:
                try:
                    async with asyncio.timeout(cls.SHUTDOWN_OPERATION_TIMEOUT_SECONDS):
                        await cls._stop_peer()
                except TimeoutError:
                    Logger.warning(f"Timed out stopping JobQueue peer {cls.name} after poller exit.")
            cls.is_running = False
            if cls._poller_task is current:
                cls._poller_task = None
            for task_id, future in list(cls._pending.items()):
                if not future.done():
                    future.set_result(
                        RpcResponse(
                            task_id,
                            "failed",
                            {
                                "rpc": PROTOCOL_VERSION,
                                "error": {
                                    "code": "unavailable",
                                    "type": "RpcUnavailableError",
                                    "message": "Local RPC result pump stopped.",
                                },
                            },
                        )
                    )
            pending_task_ids = list(cls._pending)
            if pending_task_ids:
                try:
                    await cls._abandon_with_timeout(pending_task_ids)
                except Exception:
                    Logger.exception(f"Failed to clean up {len(pending_task_ids)} RPCs after result pump stopped.")
            if backend_started or backend.ready:
                try:
                    await asyncio.shield(backend.close())
                except Exception:
                    Logger.exception(f"Failed to close JobQueue backend {backend.name}.")
