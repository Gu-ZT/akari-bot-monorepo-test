"""WebSocket JobQueue 后端及独立 Hub 实现。"""

from __future__ import annotations

import asyncio
import hmac
from http import HTTPStatus
import ipaddress
import math
import random
from collections.abc import Collection
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any, cast
from urllib.parse import urlparse
from uuid import uuid4

import orjson
from websockets.asyncio.client import ClientConnection, connect as ws_connect
from websockets.asyncio.server import Request, Response, Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed, InvalidStatus

from .errors import RpcProtocolError, RpcTimeoutError, RpcUnavailableError
from .peer import PeerIdentity, PeerRecord, PeerRegistryBase, PeerSelector, PeerState, ServiceRoute
from .transport import (
    JsonValue,
    MAX_RPC_TRACEBACK_LENGTH,
    BatchSendResult,
    PROTOCOL_VERSION,
    RpcRequest,
    RpcResponse,
    validate_json_value,
)


_PEER_STATES = frozenset({"starting", "ready", "maintenance", "draining", "stopped"})
_RPC_CONTEXT_MARKER = "--- RPC request context ---"
_FATAL_CLOSE_CODES = frozenset({1002, 1003, 1008})
_FATAL_UPGRADE_STATUSES = frozenset({400, 401, 403, 404, 405, 426})


class WebSocketBackendError(RpcUnavailableError):
    pass


class WebSocketProtocolError(RpcProtocolError):
    pass


class WebSocketCommandTimeout(RpcTimeoutError):
    pass


def _is_fatal_disconnect(exc: BaseException) -> bool:
    if isinstance(exc, WebSocketProtocolError):
        return True
    if isinstance(exc, ConnectionClosed):
        code = exc.rcvd.code if exc.rcvd is not None else None
        return code in _FATAL_CLOSE_CODES
    if isinstance(exc, InvalidStatus):
        return exc.response.status_code in _FATAL_UPGRADE_STATUSES
    return False


def _is_loopback(host: str | None) -> bool:
    if not host:
        return False
    if host.lower().rstrip(".") == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@dataclass(frozen=True)
class WebSocketSettings:
    mode: str = "embedded"
    url: str = "ws://127.0.0.1:8765/jobqueue"
    token: str = ""
    queue_size: int = 1000
    max_message_bytes: int = 1048576
    command_timeout: float = 10
    heartbeat_seconds: float = 15

    def __post_init__(self) -> None:
        if not isinstance(self.mode, str):
            raise TypeError("JobQueue WebSocket mode must be a string")
        mode = self.mode.strip().lower()
        if mode not in ("embedded", "external"):
            raise ValueError("JobQueue WebSocket mode must be embedded or external")
        if not isinstance(self.url, str):
            raise TypeError("JobQueue WebSocket URL must be a string")
        url = self.url.strip()
        try:
            parsed = urlparse(url)
            port = parsed.port
        except ValueError as exc:
            raise ValueError("JobQueue WebSocket URL contains an invalid host or port") from exc
        if parsed.scheme not in ("ws", "wss") or not parsed.hostname:
            raise ValueError("JobQueue WebSocket URL must use ws or wss and include a host")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("JobQueue WebSocket URL must not contain credentials")
        if parsed.fragment:
            raise ValueError("JobQueue WebSocket URL must not contain a fragment")
        if port is not None and not 0 <= port <= 65535:
            raise ValueError("JobQueue WebSocket URL port must be between 0 and 65535")
        if not isinstance(self.token, str):
            raise TypeError("JobQueue WebSocket token must be a string")
        for field_name in ("queue_size", "max_message_bytes"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"JobQueue WebSocket {field_name} must be a positive integer")
        for field_name in ("command_timeout", "heartbeat_seconds"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"JobQueue WebSocket {field_name} must be a positive finite duration")
        if not self.token and not _is_loopback(parsed.hostname):
            raise ValueError("A JobQueue WebSocket token is required for non-loopback connections")
        if not _is_loopback(parsed.hostname) and parsed.scheme != "wss":
            raise ValueError("Remote JobQueue WebSocket connections must use wss")
        if mode == "embedded" and not _is_loopback(parsed.hostname):
            raise ValueError("Embedded JobQueue WebSocket Hub URLs must use a loopback host")
        if mode == "embedded" and parsed.scheme != "ws":
            raise ValueError("Embedded JobQueue WebSocket Hub URLs must use ws; terminate TLS at an external Hub")
        if not parsed.path:
            parsed = parsed._replace(path="/jobqueue")
            url = parsed.geturl()
        object.__setattr__(self, "mode", mode)
        object.__setattr__(self, "url", url)

    @property
    def embedded(self) -> bool:
        return self.mode == "embedded"

    @property
    def bind_host(self) -> str:
        return cast(str, urlparse(self.url).hostname)

    @property
    def bind_port(self) -> int:
        parsed = urlparse(self.url)
        port = parsed.port
        return port if port is not None else (443 if parsed.scheme == "wss" else 80)

    @property
    def path(self) -> str:
        return urlparse(self.url).path or "/jobqueue"

    @classmethod
    def from_config(cls) -> "WebSocketSettings":
        from akaribot.core.config.jobqueue import JobQueueConfig, JobQueueSecretConfig

        settings = cls(
            mode=JobQueueConfig.jobqueue_websocket_mode,
            url=JobQueueConfig.jobqueue_websocket_url,
            token=JobQueueSecretConfig.jobqueue_websocket_token,
            queue_size=JobQueueConfig.jobqueue_websocket_queue_size,
            max_message_bytes=JobQueueConfig.jobqueue_websocket_max_message_bytes,
            command_timeout=JobQueueConfig.jobqueue_websocket_command_timeout,
        )
        if settings.bind_port == 0:
            raise ValueError("Configured JobQueue WebSocket URL port must be between 1 and 65535")
        return settings


def _identity_to_wire(identity: PeerIdentity) -> dict[str, Any]:
    return {
        "peer_id": identity.peer_id,
        "node_id": identity.node_id,
        "role": identity.role,
        "service": identity.service,
        "capabilities": list(identity.capabilities),
        "metadata": identity.metadata,
    }


def _identity_from_wire(value: Any, *, validate_json: bool = True) -> PeerIdentity:
    if not isinstance(value, dict):
        raise WebSocketProtocolError("Peer identity must be an object")
    peer_id = value.get("peer_id")
    node_id = value.get("node_id")
    role = value.get("role")
    service = value.get("service")
    capabilities = value.get("capabilities", [])
    metadata = value.get("metadata", {})
    if not isinstance(peer_id, str) or not peer_id or len(peer_id) > 128:
        raise WebSocketProtocolError("Peer identity contains an invalid peer ID")
    if node_id is not None and (not isinstance(node_id, str) or not node_id or len(node_id) > 128):
        raise WebSocketProtocolError("Peer identity contains an invalid node ID")
    if not isinstance(role, str) or not role or len(role) > 32:
        raise WebSocketProtocolError("Peer identity contains an invalid role")
    if not isinstance(service, str) or not service or len(service) > 128:
        raise WebSocketProtocolError("Peer identity contains an invalid service")
    if not isinstance(capabilities, list) or any(not isinstance(item, str) or not item for item in capabilities):
        raise WebSocketProtocolError("Peer identity contains invalid capabilities")
    if not isinstance(metadata, dict):
        raise WebSocketProtocolError("Peer identity metadata must be an object")
    if validate_json:
        try:
            validate_json_value(metadata)
        except (TypeError, ValueError) as exc:
            raise WebSocketProtocolError("Peer identity metadata must be JSON serializable") from exc
    return PeerIdentity(peer_id, role, service, node_id, tuple(capabilities), metadata)


def _record_to_wire(record: PeerRecord) -> dict[str, Any]:
    return record.snapshot()


def _record_from_wire(value: Any, *, validate_json: bool = True) -> PeerRecord:
    if not isinstance(value, dict):
        raise WebSocketProtocolError("Peer record must be an object")
    identity = _identity_from_wire(value, validate_json=validate_json)
    state = value.get("state")
    lease_until = value.get("lease_until")
    if state not in _PEER_STATES:
        raise WebSocketProtocolError("Peer record contains an invalid state")
    if isinstance(lease_until, bool) or not isinstance(lease_until, (int, float)) or not math.isfinite(lease_until):
        raise WebSocketProtocolError("Peer record contains an invalid lease timestamp")
    return PeerRecord(
        identity.peer_id,
        identity.node_id,
        identity.role,
        identity.service,
        state,
        identity.capabilities,
        identity.metadata,
        datetime.fromtimestamp(lease_until, UTC),
    )


def _selector_to_wire(selector: PeerSelector) -> dict[str, list[str]]:
    return {
        "peer_ids": list(selector.peer_ids),
        "node_ids": list(selector.node_ids),
        "roles": list(selector.roles),
        "services": list(selector.services),
        "capabilities": list(selector.capabilities),
        "exclude_peer_ids": list(selector.exclude_peer_ids),
    }


def _selector_from_wire(value: Any) -> PeerSelector:
    if not isinstance(value, dict):
        raise WebSocketProtocolError("Peer selector must be an object")
    fields = {}
    for name in ("peer_ids", "node_ids", "roles", "services", "capabilities", "exclude_peer_ids"):
        item = value.get(name, [])
        if not isinstance(item, list):
            raise WebSocketProtocolError(f"Peer selector {name} must be an array")
        fields[name] = tuple(item)
    try:
        return PeerSelector(**fields)
    except (TypeError, ValueError) as exc:
        raise WebSocketProtocolError(str(exc)) from exc


def _matches_selector(record: PeerRecord, selector: PeerSelector) -> bool:
    return (
        (not selector.peer_ids or record.peer_id in selector.peer_ids)
        and (not selector.node_ids or record.node_id in selector.node_ids)
        and (not selector.roles or record.role in selector.roles)
        and (not selector.services or record.service in selector.services)
        and record.peer_id not in selector.exclude_peer_ids
        and (not selector.capabilities or set(selector.capabilities).issubset(record.capabilities))
    )


def _request_to_wire(request: RpcRequest) -> dict[str, Any]:
    return {
        "task_id": request.task_id,
        "target": request.target,
        "method": request.method,
        "payload": request.payload,
        "deadline": request.deadline,
        "version": request.version,
        "source_peer_id": request.source_peer_id,
        "correlation_id": request.correlation_id,
        "message_kind": request.message_kind,
        "expects_response": request.expects_response,
        "caller_traceback": request.caller_traceback,
    }


def _truncate_text_for_bytes(
    value: str,
    max_bytes: int,
    marker: str = "\n... traceback truncated ...\n",
) -> str:
    if max_bytes <= 0:
        return ""
    encoded = value.encode("utf-8")
    if len(encoded) <= max_bytes:
        return value
    marker_bytes = marker.encode("utf-8")
    if max_bytes <= len(marker_bytes):
        return encoded[:max_bytes].decode("utf-8", errors="ignore")
    remaining = max_bytes - len(marker_bytes)
    head_bytes = remaining // 2
    tail_bytes = remaining - head_bytes
    head = encoded[:head_bytes].decode("utf-8", errors="ignore")
    tail = encoded[-tail_bytes:].decode("utf-8", errors="ignore") if tail_bytes else ""
    return head + marker + tail


def _request_batch_fits(requests: list[RpcRequest], max_bytes: int) -> bool:
    try:
        _encode_frame(
            {
                "type": "command",
                "id": "0" * 36,
                "op": "send_many",
                "requests": [_request_to_wire(request) for request in requests],
            },
            max_bytes,
        )
    except WebSocketProtocolError:
        return False
    return True


def _fit_request_tracebacks(
    requests: list[RpcRequest],
    max_bytes: int,
    *,
    skip_initial_check: bool = False,
) -> list[RpcRequest]:
    if not skip_initial_check and _request_batch_fits(requests, max_bytes):
        return requests
    if not any(isinstance(request.caller_traceback, str) and request.caller_traceback for request in requests):
        return requests

    best: list[RpcRequest] | None = None
    low, high = 0.0, 1.0
    for _ in range(16):
        ratio = (low + high) / 2
        candidate = [
            replace(
                request,
                caller_traceback=(
                    _truncate_text_for_bytes(
                        request.caller_traceback,
                        int(len(request.caller_traceback.encode("utf-8")) * ratio),
                    )
                    if isinstance(request.caller_traceback, str)
                    else request.caller_traceback
                ),
            )
            for request in requests
        ]
        if _request_batch_fits(candidate, max_bytes):
            best = candidate
            low = ratio
        else:
            high = ratio
    return best or requests


def _encode_request_batch_command(command_id: str, requests: list[RpcRequest], max_bytes: int) -> bytes:
    frame = {
        "type": "command",
        "id": command_id,
        "op": "send_many",
        "requests": [_request_to_wire(request) for request in requests],
    }
    try:
        return _encode_frame(frame, max_bytes)
    except WebSocketProtocolError:
        fitted = _fit_request_tracebacks(requests, max_bytes, skip_initial_check=True)
        if fitted is requests:
            raise
        return _encode_frame(
            {
                "type": "command",
                "id": command_id,
                "op": "send_many",
                "requests": [_request_to_wire(request) for request in fitted],
            },
            max_bytes,
        )


def _encode_request_frame(request: RpcRequest, max_bytes: int) -> bytes | None:
    try:
        return _encode_frame({"type": "request", "request": _request_to_wire(request)}, max_bytes)
    except WebSocketProtocolError:
        if not isinstance(request.caller_traceback, str) or not request.caller_traceback:
            return None
        traceback_bytes = len(request.caller_traceback.encode("utf-8"))
        best_payload: bytes | None = None
        low, high = 0, traceback_bytes
        while low <= high:
            budget = (low + high) // 2
            candidate = replace(
                request,
                caller_traceback=_truncate_text_for_bytes(request.caller_traceback, budget),
            )
            try:
                best_payload = _encode_frame({"type": "request", "request": _request_to_wire(candidate)}, max_bytes)
                low = budget + 1
            except WebSocketProtocolError:
                high = budget - 1
        return best_payload


def _request_from_wire(value: Any, *, validate_json: bool = True) -> RpcRequest:
    if not isinstance(value, dict):
        raise WebSocketProtocolError("RPC request must be an object")
    task_id = value.get("task_id")
    target = value.get("target")
    method = value.get("method")
    deadline = value.get("deadline")
    version = value.get("version")
    source_peer_id = value.get("source_peer_id")
    correlation_id = value.get("correlation_id")
    message_kind = value.get("message_kind")
    expects_response = value.get("expects_response")
    caller_traceback = value.get("caller_traceback")
    if not isinstance(task_id, str) or not task_id or len(task_id) > 128:
        raise WebSocketProtocolError("RPC request contains an invalid task ID")
    if not isinstance(target, str) or not target or len(target) > 512:
        raise WebSocketProtocolError("RPC request contains an invalid target")
    if not isinstance(method, str) or not method or len(method) > 512:
        raise WebSocketProtocolError("RPC request contains an invalid method")
    if isinstance(deadline, bool) or not isinstance(deadline, (int, float)) or not math.isfinite(deadline):
        raise WebSocketProtocolError("RPC request contains an invalid deadline")
    if isinstance(version, bool) or not isinstance(version, int):
        raise WebSocketProtocolError("RPC request contains an invalid protocol version")
    if source_peer_id is not None and (not isinstance(source_peer_id, str) or not source_peer_id):
        raise WebSocketProtocolError("RPC request contains an invalid source peer ID")
    if correlation_id is not None and (not isinstance(correlation_id, str) or not correlation_id):
        raise WebSocketProtocolError("RPC request contains an invalid correlation ID")
    if caller_traceback is not None and (
        not isinstance(caller_traceback, str) or len(caller_traceback) > MAX_RPC_TRACEBACK_LENGTH
    ):
        raise WebSocketProtocolError("RPC request contains an invalid caller traceback")
    if message_kind not in ("rpc", "signal") or not isinstance(expects_response, bool):
        raise WebSocketProtocolError("RPC request contains invalid delivery options")
    payload = value.get("payload")
    if validate_json:
        try:
            validate_json_value(payload)
        except (TypeError, ValueError) as exc:
            raise WebSocketProtocolError("RPC request payload must be JSON serializable") from exc
    return RpcRequest(
        task_id,
        target,
        method,
        payload,
        float(deadline),
        version,
        source_peer_id,
        correlation_id,
        message_kind,
        expects_response,
        caller_traceback,
    )


def _response_to_wire(response: RpcResponse) -> dict[str, Any]:
    return {"task_id": response.task_id, "status": response.status, "envelope": response.envelope}


def _response_frame_fits(response: RpcResponse, max_bytes: int) -> bool:
    try:
        _encode_frame({"type": "response", "response": _response_to_wire(response)}, max_bytes)
    except WebSocketProtocolError:
        return False
    return True


def _fit_error_response(
    response: RpcResponse,
    max_bytes: int,
    *,
    skip_initial_check: bool = False,
) -> RpcResponse:
    # The caller retains the original request (and therefore its local caller
    # stack), so omitting the remote diagnostic is preferable to losing the
    # response altogether.
    if not skip_initial_check and _response_frame_fits(response, max_bytes):
        return response
    envelope = response.envelope
    if not isinstance(envelope, dict):
        return response
    error = envelope.get("error")
    if not isinstance(error, dict):
        return response
    diagnostic_keys = {"traceback", "caller_traceback", "remote_traceback"}
    compact_error = {key: value for key, value in error.items() if key not in diagnostic_keys}
    compact_envelope = {**envelope, "error": compact_error}
    compact_response = RpcResponse(response.task_id, response.status, compact_envelope)
    diagnostic = error.get("traceback")
    if isinstance(diagnostic, str) and _response_frame_fits(compact_response, max_bytes):
        # 通过二分查找在单帧大小上限内保留尽可能完整的远端调用栈，避免长消息超出帧大小限制。
        # 裁剪前先移除接收方附加的请求上下文后缀，以便调用方重建当前进程上下文。
        if _RPC_CONTEXT_MARKER in diagnostic:
            diagnostic = diagnostic.split(_RPC_CONTEXT_MARKER, 1)[0].rstrip()
        low, high = 0, len(diagnostic.encode("utf-8"))
        best = compact_response
        while low <= high:
            budget = (low + high) // 2
            candidate_error = {**compact_error, "traceback": _truncate_text_for_bytes(diagnostic, budget)}
            candidate = RpcResponse(response.task_id, response.status, {**envelope, "error": candidate_error})
            if _response_frame_fits(candidate, max_bytes):
                best = candidate
                low = budget + 1
            else:
                high = budget - 1
        return best
    if _response_frame_fits(compact_response, max_bytes):
        return compact_response

    # 极小上限可能无法容纳原始消息。
    # 先以短消息返回，保持协议结构合法，再交由调用方处理无法满足的帧上限。
    minimal_error = {
        "code": error.get("code", "rpc_error"),
        "type": error.get("type", "RpcError"),
        "message": "RPC error",
    }
    minimal = RpcResponse(response.task_id, response.status, {"rpc": envelope.get("rpc"), "error": minimal_error})
    return minimal if _response_frame_fits(minimal, max_bytes) else response


def _encode_response_frame(response: RpcResponse, max_bytes: int) -> bytes:
    try:
        return _encode_frame({"type": "response", "response": _response_to_wire(response)}, max_bytes)
    except WebSocketProtocolError:
        fitted = _fit_error_response(response, max_bytes, skip_initial_check=True)
        if fitted is response:
            raise
        return _encode_frame({"type": "response", "response": _response_to_wire(fitted)}, max_bytes)


def _response_from_wire(value: Any, *, validate_json: bool = True) -> RpcResponse:
    if not isinstance(value, dict):
        raise WebSocketProtocolError("RPC response must be an object")
    task_id = value.get("task_id")
    status = value.get("status")
    if not isinstance(task_id, str) or not task_id or len(task_id) > 128:
        raise WebSocketProtocolError("RPC response contains an invalid task ID")
    if status not in ("done", "failed", "timeout"):
        raise WebSocketProtocolError("RPC response contains an invalid status")
    envelope = value.get("envelope")
    if validate_json:
        try:
            validate_json_value(envelope)
        except (TypeError, ValueError) as exc:
            raise WebSocketProtocolError("RPC response envelope must be JSON serializable") from exc
    return RpcResponse(task_id, status, envelope)


def _encode_frame(frame: dict[str, Any], max_bytes: int) -> bytes:
    try:
        payload = orjson.dumps(frame)
    except (TypeError, ValueError) as exc:
        raise WebSocketProtocolError("WebSocket frame must be JSON serializable") from exc
    if len(payload) > max_bytes:
        raise WebSocketProtocolError(f"WebSocket frame exceeds the {max_bytes}-byte limit")
    return payload


def _decode_frame(data: bytes | str, max_bytes: int) -> dict[str, Any]:
    payload = data.encode() if isinstance(data, str) else data
    if len(payload) > max_bytes:
        raise WebSocketProtocolError(f"WebSocket frame exceeds the {max_bytes}-byte limit")
    try:
        frame = orjson.loads(payload)
    except orjson.JSONDecodeError as exc:
        raise WebSocketProtocolError("WebSocket frame is not valid JSON") from exc
    if not isinstance(frame, dict) or not isinstance(frame.get("type"), str):
        raise WebSocketProtocolError("WebSocket frame must be an object with a type")
    return frame


@dataclass
class _HubDelivery:
    request: RpcRequest
    source_peer_id: str
    target_peer_id: str


@dataclass
class _HubConnection:
    peer_id: str
    websocket: ServerConnection
    outbound: asyncio.PriorityQueue[tuple[int, int, bytes]]
    delivery_limit: int
    sequence: int = 0
    delivery_pending: int = 0
    sender_task: asyncio.Task[None] | None = None

    def enqueue(self, payload: bytes, *, control: bool) -> bool:
        if not control and self.delivery_pending >= self.delivery_limit:
            return False
        try:
            self.outbound.put_nowait((0 if control else 1, self.sequence, payload))
        except asyncio.QueueFull:
            return False
        self.sequence += 1
        if not control:
            self.delivery_pending += 1
        return True


class WebSocketHub:
    """维护连接、在线节点列表以及非持久化投递状态的独立 Hub。"""

    LEASE_SECONDS = 45
    MAINTENANCE_LEASE_SECONDS = 600
    STOPPED_RETENTION_SECONDS = 86400
    EXPIRY_INTERVAL_SECONDS = 1.0

    def __init__(self, settings: WebSocketSettings):
        self.settings = settings
        self.connections: dict[str, _HubConnection] = {}
        self.peers: dict[str, PeerRecord] = {}
        self.deliveries: dict[str, _HubDelivery] = {}
        self._route_cursors: dict[str, int] = {}
        self._lock = asyncio.Lock()
        self._server: Server | None = None
        self._server_task: asyncio.Task[None] | None = None
        self._expiry_task: asyncio.Task[None] | None = None
        self._closing = False
        self.bound_port = settings.bind_port

    @property
    def port(self) -> int:
        return self.bound_port

    @property
    def url(self) -> str:
        host = self.settings.bind_host
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        return f"ws://{host}:{self.bound_port}{self.settings.path}"

    @property
    def bound_url(self) -> str:
        return self.url

    def _process_request(self, connection: ServerConnection, request: Request) -> Response | None:
        if self._closing:
            return connection.respond(HTTPStatus.SERVICE_UNAVAILABLE, "Hub is shutting down\n")
        path = request.path.split("?", 1)[0]
        if path != self.settings.path:
            return connection.respond(HTTPStatus.NOT_FOUND, "Not Found\n")
        return None

    async def start(self) -> None:
        if self._server is not None:
            raise RuntimeError("WebSocket JobQueue Hub is already running")
        self._closing = False
        try:
            server = await serve(
                self._handle_websocket,
                host=self.settings.bind_host,
                port=self.settings.bind_port,
                process_request=self._process_request,
                max_size=self.settings.max_message_bytes,
                max_queue=max(self.settings.queue_size, 16),
                ping_interval=None,
                compression=None,
                open_timeout=self.settings.command_timeout,
                close_timeout=min(self.settings.command_timeout, 5.0),
                server_header=None,
                backlog=max(self.settings.queue_size, 128),
            )
            self._server = server
            if server.sockets:
                self.bound_port = int(server.sockets[0].getsockname()[1])
            self._server_task = asyncio.create_task(server.wait_closed(), name="jobqueue-websocket-hub-server")
            self._expiry_task = asyncio.create_task(self._expiry_loop(), name="jobqueue-websocket-hub-expiry")
        except BaseException:
            await self.close()
            raise

    async def close(self) -> None:
        self._closing = True
        expiry_task = self._expiry_task
        self._expiry_task = None
        if expiry_task is not None:
            expiry_task.cancel()
            await asyncio.gather(expiry_task, return_exceptions=True)
        async with self._lock:
            connections = list(self.connections.values())
            self.connections.clear()
            self.peers.clear()
            self.deliveries.clear()
            self._route_cursors.clear()
        for connection in connections:
            try:
                await connection.websocket.close(code=1001, reason="Hub shutting down")
            except (ConnectionClosed, RuntimeError):
                pass
            if connection.sender_task is not None:
                connection.sender_task.cancel()
        await asyncio.gather(
            *(connection.sender_task for connection in connections if connection.sender_task is not None),
            return_exceptions=True,
        )
        server = self._server
        server_task = self._server_task
        self._server = None
        self._server_task = None
        if server is not None:
            server.close()
            try:
                async with asyncio.timeout(self.settings.command_timeout):
                    await server.wait_closed()
            except TimeoutError:
                pass
        if server_task is not None and server_task is not asyncio.current_task():
            if not server_task.done():
                server_task.cancel()
            await asyncio.gather(server_task, return_exceptions=True)

    async def _expiry_loop(self) -> None:
        while True:
            await asyncio.sleep(self.EXPIRY_INTERVAL_SECONDS)
            async with self._lock:
                self._expire_locked()

    def _expire_peer_locked(self, peer_id: str, now: datetime) -> PeerRecord | None:
        record = self.peers.get(peer_id)
        if record is None:
            return None
        if record.state in ("starting", "ready", "maintenance", "draining") and record.lease_until <= now:
            stopped = replace(record, state="stopped", lease_until=now)
            self.peers[peer_id] = stopped
            self._fail_target_deliveries_locked(peer_id, "Target process lease expired.")
            self._broadcast_peer_state_locked(stopped)
            return stopped
        return record

    def _expire_locked(self) -> list[str]:
        now = datetime.now(UTC)
        expired = []
        for peer_id, record in list(self.peers.items()):
            if record.state in ("starting", "ready", "maintenance", "draining") and record.lease_until <= now:
                self._expire_peer_locked(peer_id, now)
                expired.append(peer_id)
        retention = now - timedelta(seconds=self.STOPPED_RETENTION_SECONDS)
        for peer_id, record in list(self.peers.items()):
            if record.state == "stopped" and record.lease_until < retention:
                del self.peers[peer_id]
        self._expire_deliveries_locked(now.timestamp())
        return expired

    def _expire_deliveries_locked(self, now: float) -> None:
        envelope: JsonValue = {
            "rpc": PROTOCOL_VERSION,
            "error": {
                "code": "timeout",
                "type": "RpcTimeoutError",
                "message": "Request expired before completion.",
            },
        }
        for task_id, delivery in list(self.deliveries.items()):
            if delivery.request.deadline > now:
                continue
            del self.deliveries[task_id]
            if not delivery.request.expects_response:
                continue
            source = self.connections.get(delivery.source_peer_id)
            if source is not None and not self._enqueue_frame_locked(
                source,
                {"type": "response", "response": _response_to_wire(RpcResponse(task_id, "timeout", envelope))},
            ):
                self._close_overloaded_connection(source)

    async def _sender(self, connection: _HubConnection) -> None:
        try:
            while True:
                priority, _, payload = await connection.outbound.get()
                if priority == 1:
                    connection.delivery_pending -= 1
                await connection.websocket.send(payload)
        except asyncio.CancelledError:
            raise
        except BaseException:
            try:
                await connection.websocket.close(code=1011, reason="WebSocket send failed")
            except (ConnectionClosed, RuntimeError):
                pass

    def _enqueue_frame_locked(self, connection: _HubConnection, frame: dict[str, Any], *, control: bool = True) -> bool:
        try:
            payload = _encode_frame(frame, self.settings.max_message_bytes)
        except WebSocketProtocolError:
            return False
        return connection.enqueue(payload, control=control)

    def _broadcast_peer_state_locked(self, record: PeerRecord) -> None:
        try:
            payload = _encode_frame(
                {"type": "peer_state", "peer": _record_to_wire(record)},
                self.settings.max_message_bytes,
            )
        except WebSocketProtocolError:
            return
        for connection in self.connections.values():
            connection.enqueue(payload, control=True)

    @staticmethod
    def _close_overloaded_connection(connection: _HubConnection) -> None:
        async def close() -> None:
            try:
                await connection.websocket.close(code=1013, reason="Outbound control queue is full")
            except (ConnectionClosed, RuntimeError):
                pass

        asyncio.create_task(close(), name=f"jobqueue-websocket-overload:{connection.peer_id}")

    def _fail_target_deliveries_locked(self, peer_id: str, message: str) -> None:
        envelope: JsonValue = {
            "rpc": PROTOCOL_VERSION,
            "error": {"code": "unavailable", "type": "RpcUnavailableError", "message": message},
        }
        for task_id, delivery in list(self.deliveries.items()):
            if delivery.target_peer_id != peer_id:
                continue
            del self.deliveries[task_id]
            if not delivery.request.expects_response:
                continue
            source = self.connections.get(delivery.source_peer_id)
            if source is not None:
                queued = self._enqueue_frame_locked(
                    source,
                    {"type": "response", "response": _response_to_wire(RpcResponse(task_id, "failed", envelope))},
                )
                if not queued:
                    self._close_overloaded_connection(source)

    def _disconnect_locked(self, connection: _HubConnection) -> None:
        if self.connections.get(connection.peer_id) is not connection:
            return
        del self.connections[connection.peer_id]
        record = self.peers.get(connection.peer_id)
        if record is not None and record.state != "stopped":
            record = replace(record, state="stopped", lease_until=datetime.now(UTC))
            self.peers[connection.peer_id] = record
            self._broadcast_peer_state_locked(record)
        self._fail_target_deliveries_locked(connection.peer_id, "Target process disconnected.")
        for task_id, delivery in list(self.deliveries.items()):
            if delivery.source_peer_id == connection.peer_id:
                del self.deliveries[task_id]

    async def _handle_websocket(self, websocket: ServerConnection) -> None:
        if self._closing:
            await websocket.close(code=1012, reason="Hub is shutting down")
            return
        connection = None
        try:
            payload = await asyncio.wait_for(websocket.recv(), timeout=self.settings.command_timeout)
            hello = _decode_frame(payload, self.settings.max_message_bytes)
            if hello.get("type") != "hello" or hello.get("protocol") != PROTOCOL_VERSION:
                raise WebSocketProtocolError("Unsupported JobQueue WebSocket handshake")
            provided_token = hello.get("token", "")
            if not isinstance(provided_token, str) or not hmac.compare_digest(provided_token, self.settings.token):
                await websocket.close(code=1008, reason="Authentication failed")
                return
            identity = _identity_from_wire(hello.get("identity"), validate_json=False)
            shutting_down = False
            welcome_peers: list[dict[str, Any]] = []
            async with self._lock:
                if self._closing:
                    shutting_down = True
                elif identity.peer_id in self.connections:
                    await websocket.close(code=1008, reason="Peer ID is already connected")
                    return
                else:
                    connection = _HubConnection(
                        identity.peer_id,
                        websocket,
                        asyncio.PriorityQueue(
                            maxsize=self.settings.queue_size + max(16, self.settings.queue_size // 10)
                        ),
                        self.settings.queue_size,
                    )
                    self.connections[identity.peer_id] = connection
                    welcome_peers = [_record_to_wire(record) for record in self._resolve_locked(PeerSelector.all())]
            if shutting_down:
                await websocket.close(code=1012, reason="Hub is shutting down")
                return
            try:
                welcome_payload = _encode_frame(
                    {
                        "type": "welcome",
                        "protocol": PROTOCOL_VERSION,
                        "peer_id": identity.peer_id,
                        "peers": welcome_peers,
                    },
                    self.settings.max_message_bytes,
                )
            except WebSocketProtocolError:
                welcome_payload = _encode_frame(
                    {"type": "welcome", "protocol": PROTOCOL_VERSION, "peer_id": identity.peer_id},
                    self.settings.max_message_bytes,
                )
            await websocket.send(welcome_payload)
            connection.sender_task = asyncio.create_task(
                self._sender(connection), name=f"jobqueue-websocket-send:{identity.peer_id}"
            )
            while True:
                try:
                    frame = _decode_frame(await websocket.recv(), self.settings.max_message_bytes)
                    if frame.get("type") == "command":
                        await self._handle_command(connection, frame)
                    elif frame.get("type") == "response":
                        await self._handle_response(connection, frame)
                    else:
                        raise WebSocketProtocolError("Unsupported JobQueue WebSocket frame type")
                except WebSocketProtocolError as exc:
                    async with self._lock:
                        if not self._enqueue_frame_locked(connection, {"type": "error", "message": str(exc)}):
                            break
        except ConnectionClosed:
            pass
        except (TimeoutError, WebSocketProtocolError):
            try:
                await websocket.close(code=1002, reason="Invalid JobQueue protocol")
            except (ConnectionClosed, RuntimeError):
                pass
        finally:
            if connection is not None:
                async with self._lock:
                    self._disconnect_locked(connection)
                if connection.sender_task is not None:
                    connection.sender_task.cancel()
                    await asyncio.gather(connection.sender_task, return_exceptions=True)

    async def _handle_command(self, connection: _HubConnection, frame: dict[str, Any]) -> None:
        command_id = frame.get("id")
        operation = frame.get("op")
        if not isinstance(command_id, str) or not command_id or not isinstance(operation, str):
            raise WebSocketProtocolError("JobQueue command requires a valid ID and operation")
        try:
            async with self._lock:
                result = self._execute_command_locked(connection, operation, frame)
            response = {"type": "command_result", "id": command_id, "ok": True, "result": result}
        except (WebSocketProtocolError, ValueError, TypeError) as exc:
            response = {"type": "command_result", "id": command_id, "ok": False, "error": str(exc)}
        async with self._lock:
            if not self._enqueue_frame_locked(connection, response):
                await connection.websocket.close(code=1013, reason="Outbound queue is full")

    def _execute_command_locked(self, connection: _HubConnection, operation: str, frame: dict[str, Any]) -> Any:
        now = datetime.now(UTC)
        if operation in ("register", "renew"):
            identity = _identity_from_wire(frame.get("identity"), validate_json=False)
            if identity.peer_id != connection.peer_id:
                raise WebSocketProtocolError("A connection may only register its authenticated peer ID")
            current = self._expire_peer_locked(identity.peer_id, now)
            if operation == "renew" and (current is None or current.state not in ("starting", "ready")):
                return False
            state = frame.get("state", "starting") if operation == "register" else "ready"
            if state not in _PEER_STATES:
                raise WebSocketProtocolError("Peer registration contains an invalid state")
            record = PeerRecord(
                identity.peer_id,
                identity.node_id,
                identity.role,
                identity.service,
                state,
                identity.capabilities,
                identity.metadata,
                now + timedelta(seconds=self.LEASE_SECONDS),
            )
            self.peers[identity.peer_id] = record
            if operation == "register":
                self._broadcast_peer_state_locked(record)
            return _record_to_wire(record) if operation == "register" else True
        if operation == "set_state":
            peer_id = frame.get("peer_id")
            state = frame.get("state")
            lease_seconds = frame.get("lease_seconds")
            if peer_id != connection.peer_id or state not in _PEER_STATES:
                raise WebSocketProtocolError("A connection may only update its own valid peer state")
            current = self.peers.get(peer_id)
            if current is None:
                return False
            if lease_seconds is None:
                lease_seconds = self.LEASE_SECONDS
            if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or lease_seconds <= 0:
                raise WebSocketProtocolError("Peer state lease must be a positive integer")
            record = replace(
                current,
                state=state,
                lease_until=now + timedelta(seconds=lease_seconds),
            )
            self.peers[peer_id] = record
            self._broadcast_peer_state_locked(record)
            return True
        if operation == "unregister":
            peer_id = frame.get("peer_id")
            if peer_id != connection.peer_id:
                raise WebSocketProtocolError("A connection may only unregister itself")
            current = self.peers.get(peer_id)
            if current is None:
                return False
            record = replace(current, state="stopped", lease_until=now)
            self.peers[peer_id] = record
            self._fail_target_deliveries_locked(peer_id, "Target process stopped before completing the request.")
            self._broadcast_peer_state_locked(record)
            return True
        if operation == "lookup":
            peer_id = frame.get("peer_id")
            if not isinstance(peer_id, str) or not peer_id:
                raise WebSocketProtocolError("Peer lookup requires a valid peer ID")
            record = self._expire_peer_locked(peer_id, now)
            return _record_to_wire(record) if record is not None else None
        if operation == "resolve":
            selector = _selector_from_wire(frame.get("selector"))
            return [_record_to_wire(record) for record in self._resolve_locked(selector)]
        if operation == "expire":
            return self._expire_locked()
        if operation == "send_many":
            values = frame.get("requests")
            if not isinstance(values, list):
                raise WebSocketProtocolError("Batch delivery requires a request array")
            accepted: list[str] = []
            rejected: dict[str, str] = {}
            seen: set[str] = set()
            parsed: list[RpcRequest] = []
            duplicate_ids: set[str] = set()
            for value in values:
                request = _request_from_wire(value, validate_json=False)
                if request.task_id in seen:
                    duplicate_ids.add(request.task_id)
                seen.add(request.task_id)
                parsed.append(request)
            for request in parsed:
                if request.task_id in duplicate_ids or request.task_id in self.deliveries:
                    rejected[request.task_id] = "Duplicate JobQueue task ID."
                    continue
                request = replace(request, source_peer_id=connection.peer_id)
                target = self._select_target_locked(request.target)
                if target is None:
                    rejected[request.task_id] = "No ready WebSocket peer is available for this target."
                    continue
                target_connection = self.connections.get(target.peer_id)
                if target_connection is None:
                    rejected[request.task_id] = "The selected WebSocket peer is disconnected."
                    continue
                delivery = _HubDelivery(request, connection.peer_id, target.peer_id)
                self.deliveries[request.task_id] = delivery
                payload = _encode_request_frame(
                    replace(request, target=target.peer_id),
                    self.settings.max_message_bytes,
                )
                if payload is None or not target_connection.enqueue(payload, control=False):
                    del self.deliveries[request.task_id]
                    rejected[request.task_id] = "The target WebSocket peer is applying backpressure."
                    continue
                accepted.append(request.task_id)
            return {"accepted": accepted, "rejected": rejected, "unknown": []}
        if operation == "abandon":
            task_ids = frame.get("task_ids")
            if not isinstance(task_ids, list) or any(not isinstance(task_id, str) for task_id in task_ids):
                raise WebSocketProtocolError("Abandon requires an array of task IDs")
            for task_id in task_ids:
                delivery = self.deliveries.get(task_id)
                if delivery is not None and delivery.source_peer_id == connection.peer_id:
                    del self.deliveries[task_id]
            return True
        raise WebSocketProtocolError(f"Unsupported JobQueue command: {operation}")

    def _resolve_locked(self, selector: PeerSelector) -> list[PeerRecord]:
        now = datetime.now(UTC)
        records = [
            record
            for record in self.peers.values()
            if record.state == "ready"
            and record.lease_until > now
            and record.peer_id in self.connections
            and _matches_selector(record, selector)
        ]
        return sorted(records, key=lambda record: record.peer_id)

    def _select_target_locked(self, target: str) -> PeerRecord | None:
        direct = self.peers.get(target)
        now = datetime.now(UTC)
        if (
            direct is not None
            and direct.state == "ready"
            and direct.lease_until > now
            and direct.peer_id in self.connections
        ):
            return direct
        candidates = self._resolve_locked(PeerSelector.service(target))
        if not candidates:
            return None
        cursor = self._route_cursors.get(target, 0)
        self._route_cursors[target] = cursor + 1
        return candidates[cursor % len(candidates)]

    async def _handle_response(self, connection: _HubConnection, frame: dict[str, Any]) -> None:
        response = _response_from_wire(frame.get("response"), validate_json=False)
        async with self._lock:
            delivery = self.deliveries.get(response.task_id)
            if delivery is None:
                return
            if delivery.target_peer_id != connection.peer_id:
                raise WebSocketProtocolError("A peer may only respond to requests delivered to itself")
            del self.deliveries[response.task_id]
            if not delivery.request.expects_response:
                return
            source = self.connections.get(delivery.source_peer_id)
            if source is not None:
                try:
                    payload = _encode_response_frame(response, self.settings.max_message_bytes)
                except WebSocketProtocolError:
                    self._close_overloaded_connection(source)
                else:
                    if not source.enqueue(payload, control=True):
                        self._close_overloaded_connection(source)


class _WebSocketConnection:
    RECONNECT_INITIAL_DELAY = 0.1
    RECONNECT_MAX_DELAY = 5.0
    RECONNECT_FACTOR = 2.0
    RECONNECT_JITTER = 0.2

    def __init__(self, settings: WebSocketSettings):
        self.settings = settings
        self.identity: PeerIdentity | None = None
        self.websocket: ClientConnection | None = None
        self.reader_task: asyncio.Task[None] | None = None
        self.commands: dict[str, asyncio.Future[Any]] = {}
        self.incoming: asyncio.Queue[RpcRequest] = asyncio.Queue(maxsize=settings.queue_size)
        self.responses: dict[str, RpcResponse] = {}
        self.peer_states: dict[str, PeerRecord] = {}
        self._peer_states_seeded = False
        self._peer_state_version = 0
        self._activity_event = asyncio.Event()
        self._send_lock = asyncio.Lock()
        self._command_slots = asyncio.BoundedSemaphore(settings.queue_size)
        self._error: BaseException | None = None
        self._closing = False
        self._reconnecting = False
        self._registered_state: PeerState | None = None
        self._sent_task_ids: set[str] = set()

    @property
    def connected(self) -> bool:
        return self.websocket is not None and self._error is None

    def _store_peer_state(self, record: PeerRecord) -> None:
        if record.peer_id not in self.peer_states and len(self.peer_states) >= self.settings.queue_size:
            del self.peer_states[next(iter(self.peer_states))]
            self._peer_states_seeded = False
        self.peer_states[record.peer_id] = record

    def replace_peer_states(self, records: list[PeerRecord]) -> None:
        self.peer_states.clear()
        if len(records) > self.settings.queue_size:
            self._peer_states_seeded = False
            for record in records[-self.settings.queue_size :]:
                self.peer_states[record.peer_id] = record
            return
        for record in records:
            self.peer_states[record.peer_id] = record
        self._peer_states_seeded = True

    async def _open_session(self, identity: PeerIdentity) -> None:
        self.websocket = await ws_connect(
            self.settings.url,
            max_size=self.settings.max_message_bytes,
            max_queue=max(self.settings.queue_size, 16),
            ping_interval=self.settings.heartbeat_seconds,
            ping_timeout=self.settings.heartbeat_seconds,
            open_timeout=self.settings.command_timeout,
            close_timeout=min(self.settings.command_timeout, 5.0),
            compression=None,
            proxy=None,
            user_agent_header=None,
        )
        await self._send_frame(
            {
                "type": "hello",
                "protocol": PROTOCOL_VERSION,
                "token": self.settings.token,
                "identity": _identity_to_wire(identity),
            }
        )
        welcome = _decode_frame(
            await asyncio.wait_for(self.websocket.recv(), timeout=self.settings.command_timeout),
            self.settings.max_message_bytes,
        )
        if (
            welcome.get("type") != "welcome"
            or welcome.get("protocol") != PROTOCOL_VERSION
            or welcome.get("peer_id") != identity.peer_id
        ):
            raise WebSocketProtocolError("WebSocket Hub returned an invalid welcome frame")
        welcome_peers = welcome.get("peers")
        if isinstance(welcome_peers, list):
            self.replace_peer_states([_record_from_wire(item, validate_json=False) for item in welcome_peers])

    async def _close_transport(self) -> None:
        websocket = self.websocket
        self.websocket = None
        if websocket is not None:
            try:
                await websocket.close()
            except BaseException:
                pass

    async def connect(self, identity: PeerIdentity) -> None:
        if self.connected:
            raise RuntimeError("WebSocket JobQueue connection is already active")
        await self.close()
        while True:
            try:
                self.incoming.get_nowait()
            except asyncio.QueueEmpty:
                break
        self.responses.clear()
        self.peer_states.clear()
        self._peer_states_seeded = False
        self._peer_state_version = 0
        self._registered_state = None
        self._sent_task_ids.clear()
        self._activity_event.clear()
        self.identity = identity
        self._closing = False
        self._reconnecting = False
        self._error = None
        try:
            await self._open_session(identity)
            self.reader_task = asyncio.create_task(self._reader(), name=f"jobqueue-websocket-read:{identity.peer_id}")
        except BaseException:
            await self.close()
            raise

    async def close(self) -> None:
        self._closing = True
        self._reconnecting = False
        self._peer_states_seeded = False
        self._registered_state = None
        reader = self.reader_task
        self.reader_task = None
        if reader is not None and reader is not asyncio.current_task():
            reader.cancel()
        self._activity_event.set()
        if reader is not None and reader is not asyncio.current_task():
            await asyncio.gather(reader, return_exceptions=True)
        await self._close_transport()
        self.peer_states.clear()
        self._sent_task_ids.clear()
        self._fail_commands(WebSocketBackendError("WebSocket JobQueue connection closed"))
        self._closing = False

    def _fail_commands(self, error: BaseException) -> None:
        for future in self.commands.values():
            if not future.done():
                future.set_exception(error)
        self.commands.clear()

    def _fail_inflight_requests(self, message: str) -> None:
        if not self._sent_task_ids:
            return
        envelope = {
            "rpc": PROTOCOL_VERSION,
            "error": {"code": "unavailable", "type": "RpcUnavailableError", "message": message},
        }
        for task_id in list(self._sent_task_ids):
            if task_id not in self.responses:
                self.responses[task_id] = RpcResponse(task_id, "failed", envelope)
        self._sent_task_ids.clear()
        self._activity_event.set()

    def ensure_connected(self) -> None:
        if self._error is not None:
            raise WebSocketBackendError(str(self._error)) from self._error
        if not self.connected:
            raise WebSocketBackendError("WebSocket JobQueue connection is not active")

    async def _send_encoded_frame(self, payload: bytes) -> None:
        async with self._send_lock:
            websocket = self.websocket
            if websocket is None:
                raise WebSocketBackendError("WebSocket JobQueue connection is not active")
            try:
                await websocket.send(payload)
            except Exception as exc:
                raise WebSocketBackendError("Failed to send a WebSocket JobQueue frame") from exc

    async def _send_frame(self, frame: dict[str, Any]) -> None:
        await self._send_encoded_frame(_encode_frame(frame, self.settings.max_message_bytes))

    def _dispatch_frame(self, frame: dict[str, Any]) -> None:
        frame_type = frame.get("type")
        if frame_type == "command_result":
            command_id = frame.get("id")
            future = self.commands.pop(command_id, None) if isinstance(command_id, str) else None
            if future is not None and not future.done():
                if frame.get("ok") is True:
                    future.set_result(frame.get("result"))
                else:
                    future.set_exception(WebSocketBackendError(str(frame.get("error", "Hub command failed"))))
        elif frame_type == "request":
            try:
                self.incoming.put_nowait(_request_from_wire(frame.get("request"), validate_json=False))
            except asyncio.QueueFull as exc:
                raise WebSocketBackendError("Incoming WebSocket JobQueue request queue is full") from exc
            self._activity_event.set()
        elif frame_type == "response":
            response = _response_from_wire(frame.get("response"), validate_json=False)
            if response.task_id not in self.responses and len(self.responses) >= self.settings.queue_size:
                raise WebSocketBackendError("Incoming WebSocket JobQueue response queue is full")
            self.responses[response.task_id] = response
            self._activity_event.set()
        elif frame_type == "peer_state":
            record = _record_from_wire(frame.get("peer"), validate_json=False)
            self._peer_state_version += 1
            self._store_peer_state(record)
        elif frame_type == "error":
            raise WebSocketProtocolError(str(frame.get("message", "Hub protocol error")))
        else:
            raise WebSocketProtocolError("Unsupported frame from WebSocket JobQueue Hub")

    async def _reregister_on_open_session(self, identity: PeerIdentity, state: PeerState) -> None:
        websocket = self.websocket
        if websocket is None:
            raise WebSocketBackendError("WebSocket JobQueue connection is not active")
        command_id = str(uuid4())
        await self._send_frame(
            {
                "type": "command",
                "id": command_id,
                "op": "register",
                "identity": _identity_to_wire(identity),
                "state": state,
            }
        )
        async with asyncio.timeout(self.settings.command_timeout):
            while True:
                frame = _decode_frame(await websocket.recv(), self.settings.max_message_bytes)
                if frame.get("type") == "command_result" and frame.get("id") == command_id:
                    if frame.get("ok") is not True:
                        raise WebSocketProtocolError(str(frame.get("error", "Hub re-registration failed")))
                    record = _record_from_wire(frame.get("result"), validate_json=False)
                    self._store_peer_state(record)
                    return
                self._dispatch_frame(frame)

    async def _reconnect(self, initial_error: BaseException) -> bool:
        identity = self.identity
        if identity is None or self._closing or _is_fatal_disconnect(initial_error):
            return False
        self._reconnecting = True
        self._peer_states_seeded = False
        self.peer_states.clear()
        self._fail_commands(WebSocketBackendError(str(initial_error)))
        self._fail_inflight_requests("WebSocket JobQueue connection interrupted.")
        await self._close_transport()
        delay = self.RECONNECT_INITIAL_DELAY
        while not self._closing:
            wait_seconds = max(0.0, delay * (1.0 + random.uniform(-self.RECONNECT_JITTER, self.RECONNECT_JITTER)))
            await asyncio.sleep(wait_seconds)
            if self._closing:
                return False
            try:
                await self._open_session(identity)
                if self._registered_state is not None and self._registered_state != "stopped":
                    await self._reregister_on_open_session(identity, self._registered_state)
                self._error = None
                self._reconnecting = False
                self._activity_event.set()
                return True
            except asyncio.CancelledError:
                await self._close_transport()
                raise
            except BaseException as exc:
                await self._close_transport()
                if self._closing:
                    return False
                if _is_fatal_disconnect(exc):
                    self._error = exc
                    self._reconnecting = False
                    self._activity_event.set()
                    return False
                delay = min(delay * self.RECONNECT_FACTOR, self.RECONNECT_MAX_DELAY)
        return False

    async def _reader(self) -> None:
        try:
            while not self._closing:
                websocket = self.websocket
                if websocket is None:
                    return
                try:
                    while True:
                        frame = _decode_frame(await websocket.recv(), self.settings.max_message_bytes)
                        self._dispatch_frame(frame)
                except asyncio.CancelledError:
                    raise
                except BaseException as exc:
                    if self._closing:
                        return
                    if await self._reconnect(exc):
                        continue
                    if self._error is None:
                        self._error = exc
                    self._reconnecting = False
                    self._peer_states_seeded = False
                    self._activity_event.set()
                    self._fail_commands(WebSocketBackendError(str(exc)))
                    self._fail_inflight_requests("WebSocket JobQueue connection closed.")
                    return
        except asyncio.CancelledError:
            raise

    async def _command_encoded(self, operation: str, command_id: str, payload: bytes) -> Any:
        self.ensure_connected()
        acquired = False
        try:
            async with asyncio.timeout(self.settings.command_timeout):
                await self._command_slots.acquire()
            acquired = True
        except TimeoutError as exc:
            raise WebSocketCommandTimeout(
                f"WebSocket JobQueue command {operation} could not acquire a command slot"
            ) from exc
        future = asyncio.get_running_loop().create_future()
        self.commands[command_id] = future
        try:
            await self._send_encoded_frame(payload)
            try:
                async with asyncio.timeout(self.settings.command_timeout):
                    return await future
            except TimeoutError as exc:
                raise WebSocketCommandTimeout(
                    f"WebSocket JobQueue command {operation} exceeded its deadline; outcome is unknown"
                ) from exc
        finally:
            self.commands.pop(command_id, None)
            if not future.done():
                future.cancel()
            if acquired:
                self._command_slots.release()

    async def command(self, operation: str, **data: Any) -> Any:
        self.ensure_connected()
        command_id = str(uuid4())
        payload = _encode_frame(
            {"type": "command", "id": command_id, "op": operation, **data},
            self.settings.max_message_bytes,
        )
        return await self._command_encoded(operation, command_id, payload)


class WebSocketMessageTransport:
    def __init__(self, connection: _WebSocketConnection):
        self.connection = connection

    async def wait_for_activity(
        self,
        timeout: float,
        *,
        include_requests: bool = True,
        pending_task_ids: Collection[str] = (),
    ) -> None:
        """等待新请求、待匹配响应或连接断开，超时后返回以推进心跳维护。"""
        connection = self.connection
        has_ready_request = include_requests and not connection.incoming.empty()
        has_ready_response = bool(pending_task_ids) and any(
            task_id in pending_task_ids for task_id in connection.responses
        )
        has_disconnect = (
            not connection.connected and not connection._reconnecting and (include_requests or bool(pending_task_ids))
        )
        if has_ready_request or has_ready_response or has_disconnect:
            return
        # 检查队列为空与清除事件之间无让出点，单线程事件循环可避免唤醒丢失。
        connection._activity_event.clear()
        try:
            await asyncio.wait_for(connection._activity_event.wait(), timeout=timeout)
        except TimeoutError:
            pass

    async def send(self, request: RpcRequest) -> None:
        result = await self.send_many([request])
        if request.task_id in result.accepted:
            return
        if request.task_id in result.rejected:
            raise WebSocketBackendError(result.rejected[request.task_id])
        raise WebSocketCommandTimeout("WebSocket JobQueue delivery acceptance is unknown")

    async def send_many(self, requests: list[RpcRequest]) -> BatchSendResult:
        if not requests:
            return BatchSendResult()
        try:
            self.connection.ensure_connected()
            command_id = str(uuid4())
            payload = _encode_request_batch_command(
                command_id,
                requests,
                self.connection.settings.max_message_bytes,
            )
            result = await self.connection._command_encoded("send_many", command_id, payload)
        except (WebSocketBackendError, WebSocketCommandTimeout):
            return BatchSendResult(unknown=frozenset(request.task_id for request in requests))
        if not isinstance(result, dict):
            raise WebSocketProtocolError("Hub returned an invalid batch delivery result")
        try:
            batch_result = BatchSendResult(
                accepted=frozenset(result.get("accepted", [])),
                rejected=dict(result.get("rejected", {})),
                unknown=frozenset(result.get("unknown", [])),
            )
        except (TypeError, ValueError) as exc:
            raise WebSocketProtocolError("Hub returned an invalid batch delivery result") from exc
        for request in requests:
            if request.expects_response and request.task_id in batch_result.accepted:
                self.connection._sent_task_ids.add(request.task_id)
        return batch_result

    async def receive(self, targets: list[str], peer_id: str | None = None) -> list[RpcRequest]:
        requests = []
        while len(requests) < self.connection.settings.queue_size:
            try:
                requests.append(self.connection.incoming.get_nowait())
            except asyncio.QueueEmpty:
                break
        if not requests and not self.connection._reconnecting:
            self.connection.ensure_connected()
        return requests

    async def consume_responses(self, task_ids: list[str]) -> list[RpcResponse]:
        responses = []
        for task_id in task_ids:
            response = self.connection.responses.pop(task_id, None)
            if response is not None:
                self.connection._sent_task_ids.discard(task_id)
                responses.append(response)
        if not responses and not self.connection._reconnecting:
            self.connection.ensure_connected()
        return responses

    async def abandon(self, task_ids: list[str]) -> None:
        if not task_ids:
            return
        try:
            if self.connection.connected:
                await self.connection.command("abandon", task_ids=task_ids)
        finally:
            for task_id in task_ids:
                self.connection._sent_task_ids.discard(task_id)
                self.connection.responses.pop(task_id, None)

    async def respond(self, request: RpcRequest, response: RpcResponse) -> None:
        if request.task_id != response.task_id:
            raise ValueError("RPC response task ID does not match its request")
        if not self.connection.connected:
            return
        payload = _encode_response_frame(response, self.connection.settings.max_message_bytes)
        await self.connection._send_encoded_frame(payload)


class WebSocketPeerRegistry(PeerRegistryBase):
    LEASE_SECONDS = WebSocketHub.LEASE_SECONDS
    MAINTENANCE_LEASE_SECONDS = WebSocketHub.MAINTENANCE_LEASE_SECONDS
    STOPPED_RETENTION_SECONDS = WebSocketHub.STOPPED_RETENTION_SECONDS

    def __init__(self, connection: _WebSocketConnection):
        self.connection = connection

    def resolve_cached(self, selector: PeerSelector) -> list[PeerRecord] | None:
        """从本地节点状态缓存解析就绪节点，缓存未命中或租约可能过期时返回 None。"""
        if not self.connection.connected:
            return None
        now = datetime.now(UTC)
        if selector.peer_ids:
            matches: list[PeerRecord] = []
            for peer_id in selector.peer_ids:
                record = self.connection.peer_states.get(peer_id)
                if record is None or record.state != "ready" or record.lease_until <= now:
                    return None
                if _matches_selector(record, selector):
                    matches.append(record)
            return sorted(matches, key=lambda record: record.peer_id) if matches else None
        if not self.connection._peer_states_seeded:
            return None
        matches = []
        for record in self.connection.peer_states.values():
            if not _matches_selector(record, selector):
                continue
            if record.state == "ready":
                if record.lease_until <= now:
                    return None
                matches.append(record)
        return sorted(matches, key=lambda record: record.peer_id) if matches else None

    async def register(self, identity: PeerIdentity, state: PeerState = "starting") -> PeerRecord:
        version = self.connection._peer_state_version
        result = await self.connection.command("register", identity=_identity_to_wire(identity), state=state)
        record = _record_from_wire(result, validate_json=False)
        self.connection._registered_state = state
        if self.connection._peer_state_version == version:
            self.connection._store_peer_state(record)
        return record

    async def renew(self, identity: PeerIdentity) -> bool:
        if self.connection._reconnecting:
            return True
        if not self.connection.connected:
            return False
        return bool(await self.connection.command("renew", identity=_identity_to_wire(identity)))

    async def set_state(self, peer_id: str, state: PeerState, lease_seconds: int | None = None) -> bool:
        if not self.connection.connected:
            return False
        updated = bool(
            await self.connection.command("set_state", peer_id=peer_id, state=state, lease_seconds=lease_seconds)
        )
        if updated and self.connection.identity is not None and peer_id == self.connection.identity.peer_id:
            self.connection._registered_state = state
        return updated

    async def unregister(self, peer_id: str) -> bool:
        if self.connection.identity is not None and peer_id == self.connection.identity.peer_id:
            self.connection._registered_state = None
        if not self.connection.connected:
            return False
        return bool(await self.connection.command("unregister", peer_id=peer_id))

    async def lookup(self, peer_id: str) -> PeerRecord | None:
        if self.connection.connected:
            cached = self.connection.peer_states.get(peer_id)
            if cached is not None and cached.state == "ready" and cached.lease_until > datetime.now(UTC):
                return cached
        version = self.connection._peer_state_version
        result = await self.connection.command("lookup", peer_id=peer_id)
        record = _record_from_wire(result, validate_json=False) if result is not None else None
        if record is not None and self.connection._peer_state_version == version:
            self.connection._store_peer_state(record)
        return record

    async def expire_stale(self) -> list[str]:
        if self.connection._reconnecting:
            return []
        result = await self.connection.command("expire")
        if not isinstance(result, list) or any(not isinstance(peer_id, str) for peer_id in result):
            raise WebSocketProtocolError("Hub returned an invalid expired-peer result")
        return result

    async def resolve(self, selector: PeerSelector | None = None) -> list[PeerRecord]:
        selector = selector or PeerSelector.all()
        if self.connection._reconnecting:
            return []
        if selector.peer_ids:
            cached = self.resolve_cached(selector)
            if cached is not None:
                return cached
        version = self.connection._peer_state_version
        result = await self.connection.command("resolve", selector=_selector_to_wire(selector))
        if not isinstance(result, list):
            raise WebSocketProtocolError("Hub returned an invalid peer resolution result")
        records = [_record_from_wire(record, validate_json=False) for record in result]
        if self.connection._peer_state_version == version:
            if selector == PeerSelector.all():
                self.connection.replace_peer_states(records)
            else:
                for record in records:
                    self.connection._store_peer_state(record)
        return records

    async def select_route(self, route: ServiceRoute) -> PeerRecord | None:
        selector = PeerSelector(
            roles=(route.role,) if route.role else (),
            services=(route.service,),
        )
        peers = self.resolve_cached(selector)
        if peers is None:
            peers = await self.resolve(selector)
        if not peers:
            return None
        return max(peers, key=lambda peer: sha256(f"{route.routing_key}\0{peer.peer_id}".encode()).digest())


class WebSocketJobQueueBackend:
    name = "websocket"

    def __init__(self, settings: WebSocketSettings):
        self.settings = settings
        self.connection = _WebSocketConnection(settings)
        self.transport = WebSocketMessageTransport(self.connection)
        self.registry = WebSocketPeerRegistry(self.connection)

    @classmethod
    def from_config(cls) -> "WebSocketJobQueueBackend":
        return cls(WebSocketSettings.from_config())

    @property
    def ready(self) -> bool:
        return self.connection.connected

    async def start(self, identity: PeerIdentity | None) -> None:
        if identity is None:
            raise ValueError("The WebSocket JobQueue backend requires a configured peer identity")
        await self.connection.connect(identity)

    async def close(self) -> None:
        await self.connection.close()


async def run_websocket_hub(stop_event=None, ready_event=None, *, poll_interval: float = 0.2) -> None:
    settings = WebSocketSettings.from_config()
    hub = WebSocketHub(settings)
    await hub.start()
    if ready_event is not None:
        ready_event.set()
    try:
        while stop_event is None or not stop_event.is_set():
            server_task = hub._server_task
            if server_task is None or server_task.done():
                if server_task is not None:
                    await server_task
                raise RuntimeError("WebSocket JobQueue Hub server stopped unexpectedly")
            await asyncio.sleep(poll_interval)
    finally:
        await hub.close()


def run_websocket_hub_process(stop_event=None, ready_event=None) -> None:
    asyncio.run(run_websocket_hub(stop_event, ready_event))


if __name__ == "__main__":
    run_websocket_hub_process()
