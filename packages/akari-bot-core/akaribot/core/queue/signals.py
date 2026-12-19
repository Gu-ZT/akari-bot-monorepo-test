"""跨进程信号广播、确认汇集与生命周期信号分发。"""

from __future__ import annotations

import asyncio
import time
import traceback
from collections.abc import Awaitable, Callable
from uuid import uuid4

from akaribot.core.logger import Logger
from akaribot.core.queue.errors import (
    RpcError,
    RpcProtocolError,
    RpcRemoteError,
    RpcTimeoutError,
    RpcUnavailableError,
)
from akaribot.core.queue.peer import (
    PeerIdentity,
    PeerRegistry,
    PeerSelector,
    SignalContext,
    SignalReceipt,
    SignalReport,
)
from akaribot.core.queue.transport import BatchSendResult, JsonValue, MessageTransport, RpcRequest, RpcResponse

type SignalHandler = Callable[[SignalContext, JsonValue], Awaitable[JsonValue]]


class SignalMixin:
    """封装 JobQueueBase 的跨进程信号注册、广播发送与确认结果汇集逻辑。"""

    name: str
    identity: PeerIdentity | None
    registry: PeerRegistry
    transport: MessageTransport
    signal_handlers: dict[str, list[SignalHandler]]
    _pending: dict[str, asyncio.Future[RpcResponse]]

    @classmethod
    def on_signal(cls, name: str, handler: SignalHandler | None = None):
        """注册当前进程节点的信号处理函数。"""

        def bind(func: SignalHandler):
            cls.signal_handlers.setdefault(name, []).append(func)
            return func

        return bind(handler) if handler is not None else bind

    @classmethod
    async def emit_signal(
        cls,
        name: str,
        payload: JsonValue,
        selector: PeerSelector | None = None,
        *,
        timeout: float | None = 30,
    ) -> SignalReceipt:
        """向匹配的就绪节点逐实例投递无需响应的广播信号。"""
        event_id = str(uuid4())
        deadline = time.time() + cls._request_duration(timeout)
        peers = []
        requests = []
        batch_result = BatchSendResult()
        submitted = False
        caller_traceback = None if name.startswith("peer.") else cls._capture_caller_traceback()
        try:
            async with asyncio.timeout(max(0, deadline - time.time())):
                peers = await cls.registry.resolve(selector)
                for peer in peers:
                    cls._update_peer_cache(peer.snapshot())
                requests = [
                    cls._request(
                        peer.peer_id,
                        name,
                        payload,
                        timeout,
                        message_kind="signal",
                        correlation_id=event_id,
                        expects_response=False,
                        deadline=deadline,
                        caller_traceback=caller_traceback,
                    )
                    for peer in peers
                ]
                if requests:
                    batch_result = await cls.transport.send_many(requests)
                    cls._validate_batch_result(requests, batch_result)
                submitted = True
        except RpcError as exc:
            raise cls._annotate_error(
                exc,
                method=name,
                target="fan-out",
                task_id=event_id,
                caller_traceback=caller_traceback,
            )
        except TimeoutError as exc:
            error = RpcTimeoutError(f"Signal submission {name} exceeded its deadline; acceptance is unknown.")
            raise cls._annotate_error(
                error,
                method=name,
                target="fan-out",
                task_id=event_id,
                caller_traceback=caller_traceback,
            ) from exc
        finally:
            if requests and not submitted:
                try:
                    await cls._abandon_with_timeout([request.task_id for request in requests])
                except Exception:
                    Logger.exception(f"Failed to clean up interrupted signal fan-out {event_id}.")
        task_to_peer = {request.task_id: peer.peer_id for peer, request in zip(peers, requests)}
        return SignalReceipt(
            event_id,
            {
                task_to_peer[request.task_id]: request.task_id
                for request in requests
                if request.task_id in batch_result.accepted
            },
            {
                task_to_peer[request.task_id]: batch_result.rejected[request.task_id]
                for request in requests
                if request.task_id in batch_result.rejected
            },
            tuple(task_to_peer[request.task_id] for request in requests if request.task_id in batch_result.unknown),
        )

    @classmethod
    async def gather_signal(
        cls,
        name: str,
        payload: JsonValue,
        selector: PeerSelector | None = None,
        *,
        timeout: float | None = 30,
    ) -> SignalReport:
        """向匹配的就绪节点逐实例发送信号并收集各实例的独立确认结果。"""
        event_id = str(uuid4())
        deadline = time.time() + cls._request_duration(timeout)
        peers = []
        requests = []
        futures = {}
        outcomes = []
        batch_result = BatchSendResult()
        completed = False
        caller_traceback = None if name.startswith("peer.") else cls._capture_caller_traceback()
        try:
            try:
                async with asyncio.timeout(max(0, deadline - time.time())):
                    peers = await cls.registry.resolve(selector)
                    for peer in peers:
                        cls._update_peer_cache(peer.snapshot())
                    requests = [
                        cls._request(
                            peer.peer_id,
                            name,
                            payload,
                            timeout,
                            message_kind="signal",
                            correlation_id=event_id,
                            deadline=deadline,
                            caller_traceback=caller_traceback,
                        )
                        for peer in peers
                    ]
                    for request in requests:
                        future = asyncio.get_running_loop().create_future()
                        cls._pending[request.task_id] = future
                        futures[request.task_id] = future
                    if requests:
                        batch_result = await cls.transport.send_many(requests)
                        cls._validate_batch_result(requests, batch_result)
            except RpcError as exc:
                raise cls._annotate_error(
                    exc,
                    method=name,
                    target="fan-out",
                    task_id=event_id,
                    caller_traceback=caller_traceback,
                )
            except TimeoutError as exc:
                error = RpcTimeoutError(f"Signal submission {name} exceeded its deadline; acceptance is unknown.")
                raise cls._annotate_error(
                    error,
                    method=name,
                    target="fan-out",
                    task_id=event_id,
                    caller_traceback=caller_traceback,
                ) from exc

            async def wait_one(request: RpcRequest):
                if request.task_id in batch_result.rejected:
                    return cls._annotate_error(
                        RpcUnavailableError(batch_result.rejected[request.task_id]),
                        method=name,
                        target=request.target,
                        task_id=request.task_id,
                        caller_traceback=request.caller_traceback,
                    )
                if request.task_id in batch_result.unknown:
                    return cls._annotate_error(
                        RpcUnavailableError("Signal delivery acceptance is unknown."),
                        method=name,
                        target=request.target,
                        task_id=request.task_id,
                        caller_traceback=request.caller_traceback,
                    )
                try:
                    async with asyncio.timeout(max(0, request.deadline - time.time())):
                        response = await futures[request.task_id]
                except RpcError as exc:
                    return cls._annotate_error(
                        exc,
                        method=name,
                        target=request.target,
                        task_id=request.task_id,
                        caller_traceback=request.caller_traceback,
                    )
                except TimeoutError:
                    return cls._annotate_error(
                        RpcTimeoutError("Signal acknowledgement exceeded its deadline."),
                        method=name,
                        target=request.target,
                        task_id=request.task_id,
                        caller_traceback=request.caller_traceback,
                    )
                except Exception as exc:
                    remote_traceback = traceback.format_exc()
                    return cls._annotate_error(
                        RpcRemoteError(
                            str(exc),
                            remote_type=type(exc).__name__,
                            traceback=cls._format_error_details(
                                request,
                                remote_traceback,
                                caller_traceback=request.caller_traceback,
                            ),
                            caller_traceback=request.caller_traceback or "",
                            remote_traceback=remote_traceback,
                        ),
                        method=name,
                        target=request.target,
                        task_id=request.task_id,
                        caller_traceback=request.caller_traceback,
                    )
                try:
                    return cls._decode_response(request, response)
                except RpcError as exc:
                    return cls._annotate_error(
                        exc,
                        method=name,
                        target=request.target,
                        task_id=request.task_id,
                        caller_traceback=request.caller_traceback,
                    )
                except Exception as exc:
                    remote_traceback = traceback.format_exc()
                    return cls._annotate_error(
                        RpcRemoteError(
                            str(exc),
                            remote_type=type(exc).__name__,
                            traceback=cls._format_error_details(
                                request,
                                remote_traceback,
                                caller_traceback=request.caller_traceback,
                            ),
                            caller_traceback=request.caller_traceback or "",
                            remote_traceback=remote_traceback,
                        ),
                        method=name,
                        target=request.target,
                        task_id=request.task_id,
                        caller_traceback=request.caller_traceback,
                    )

            outcomes = await asyncio.gather(*(wait_one(request) for request in requests))
            completed = True
        finally:
            abandoned = []
            for request in requests:
                future = cls._pending.pop(request.task_id, None)
                if not completed or future is None or future.cancelled() or not future.done():
                    abandoned.append(request.task_id)
                if future is not None and not future.done():
                    future.cancel()
            if abandoned:
                try:
                    await cls._abandon_with_timeout(abandoned)
                except Exception:
                    Logger.exception(f"Failed to clean up {len(abandoned)} abandoned signal deliveries.")
        results, errors = {}, {}
        for peer, outcome in zip(peers, outcomes):
            if isinstance(outcome, BaseException):
                errors[peer.peer_id] = getattr(outcome, "traceback", "") or str(outcome)
            else:
                results[peer.peer_id] = outcome
        return SignalReport(event_id, results, errors)

    @classmethod
    async def _dispatch_signal(cls, request: RpcRequest) -> JsonValue:
        context = SignalContext(request.correlation_id or request.task_id, request.source_peer_id, cls.name)
        signal_payload = request.payload
        lifecycle_signals = {
            "peer.ready",
            "peer.welcome",
            "peer.maintenance",
            "peer.resumed",
            "peer.draining",
            "peer.stopped",
        }
        request_payload = request.payload
        if request.method in lifecycle_signals and not isinstance(request_payload, dict):
            raise RpcProtocolError("Peer lifecycle signal payload must be an object.")
        # 生命周期信号的载荷已在上方校验；非字典载荷不会进入这些分支
        lifecycle_data = request_payload if isinstance(request_payload, dict) else {}
        if request.method in ("peer.ready", "peer.welcome"):
            peer_id = lifecycle_data.get("peer_id")
            if not isinstance(peer_id, str) or not peer_id:
                raise RpcProtocolError("Peer lifecycle signal is missing a valid peer ID.")
            if request.source_peer_id != peer_id:
                raise RpcProtocolError("Peer lifecycle signal source does not match its announced peer ID.")
            announced = await cls.registry.resolve(PeerSelector.peer(peer_id))
            if not announced:
                return []
            signal_payload = announced[0].snapshot()
            # 节点注册表已确认该实例重新处于 ready 状态。允许同一进程内轮询器重启后覆盖先前的 stopped 缓存，
            # 同时拒绝缺少有效租约的延迟 ready 信号。
            cls._update_peer_cache(signal_payload, force=True)
            if request.method == "peer.ready" and request.source_peer_id and cls.identity is not None:
                records = await cls.registry.resolve(PeerSelector.peer(cls.name))
                if records:
                    welcome = cls._request(
                        request.source_peer_id,
                        "peer.welcome",
                        records[0].snapshot(),
                        30,
                        message_kind="signal",
                        correlation_id=context.event_id,
                        expects_response=False,
                    )
                    await cls.transport.send(welcome)
        elif request.method in ("peer.maintenance", "peer.draining", "peer.stopped"):
            peer_id = lifecycle_data.get("peer_id")
            if not isinstance(peer_id, str) or not peer_id:
                raise RpcProtocolError("Peer lifecycle signal is missing a valid peer ID.")
            if request.source_peer_id != peer_id:
                raise RpcProtocolError("Peer lifecycle signal source does not match its announced peer ID.")
            state = {
                "peer.maintenance": "maintenance",
                "peer.draining": "draining",
                "peer.stopped": "stopped",
            }[request.method]
            announced = await cls.registry.lookup(peer_id)
            if announced is None or announced.state != state:
                return []
            signal_payload = announced.snapshot()
            cls._update_peer_cache(signal_payload)
        elif request.method == "peer.resumed":
            peer_id = lifecycle_data.get("peer_id")
            if not isinstance(peer_id, str) or not peer_id:
                raise RpcProtocolError("Peer lifecycle signal is missing a valid peer ID.")
            if request.source_peer_id != peer_id:
                raise RpcProtocolError("Peer lifecycle signal source does not match its announced peer ID.")
            records = await cls.registry.resolve(PeerSelector.peer(peer_id))
            if not records:
                return []
            signal_payload = records[0].snapshot()
            cls._update_peer_cache(signal_payload, force=True)
        handlers = cls.signal_handlers.get(request.method, [])
        outcomes = await asyncio.gather(
            *(handler(context, signal_payload) for handler in handlers), return_exceptions=True
        )
        errors = []
        results: list[JsonValue] = []
        for outcome in outcomes:
            if not isinstance(outcome, BaseException):
                results.append(outcome)
                continue
            error_traceback = "".join(
                traceback.format_exception(type(outcome), outcome, outcome.__traceback__)
            ).rstrip()
            errors.append(f"{type(outcome).__name__}: {outcome}\n{error_traceback}")
        if errors:
            raise RuntimeError("; ".join(errors))
        return results
