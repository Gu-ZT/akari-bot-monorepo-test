"""与传输方式无关的 JobQueue 消息传输协议。"""

from collections.abc import Collection
from dataclasses import dataclass, field
import math
from typing import Any, Protocol

type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]

PROTOCOL_VERSION = 2
DEFAULT_TIMEOUT_SECONDS = 7200
MAX_RPC_TRACEBACK_LENGTH = 64 * 1024


@dataclass(frozen=True)
class RpcRequest:
    task_id: str
    target: str
    method: str
    payload: JsonValue
    deadline: float
    version: int = PROTOCOL_VERSION
    source_peer_id: str | None = None
    correlation_id: str | None = None
    message_kind: str = "rpc"
    expects_response: bool = True
    caller_traceback: str | None = None


@dataclass(frozen=True)
class RpcResponse:
    task_id: str
    status: str
    envelope: JsonValue


@dataclass(frozen=True)
class BatchSendResult:
    """逐项描述批量投递结果，避免将部分成功误判定为原子失败。"""

    accepted: frozenset[str] = frozenset()
    rejected: dict[str, str] = field(default_factory=dict)
    unknown: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        accepted = frozenset(self.accepted)
        rejected = dict(self.rejected)
        unknown = frozenset(self.unknown)
        if accepted & rejected.keys() or accepted & unknown or rejected.keys() & unknown:
            raise ValueError("Batch delivery result groups must be disjoint")
        if any(not isinstance(task_id, str) or not task_id for task_id in (*accepted, *rejected, *unknown)):
            raise ValueError("Batch delivery result contains an invalid task ID")
        if any(not isinstance(reason, str) or not reason for reason in rejected.values()):
            raise ValueError("Rejected batch deliveries require a nonempty reason")
        object.__setattr__(self, "accepted", accepted)
        object.__setattr__(self, "rejected", rejected)
        object.__setattr__(self, "unknown", unknown)

    @classmethod
    def accepted_all(cls, requests: list[RpcRequest]) -> "BatchSendResult":
        return cls(accepted=frozenset(request.task_id for request in requests))


def validate_json_value(value: Any, _seen: set[int] | None = None) -> None:
    """直接递归校验对象是否为严格 JSON 兼容值，避免产生序列化临时对象。

    :param value: 待校验的对象。
    :raises TypeError: 对象类型或字典键类型无法编码为 JSON。
    :raises ValueError: 浮点值为 NaN、无穷大或存在循环引用。
    """
    value_type = type(value)
    if value_type is str or value_type is int or value_type is bool or value is None:
        return
    if value_type is float:
        if not math.isfinite(value):
            raise ValueError("Out of range float values are not JSON compliant")
        return
    if value_type is list or value_type is tuple:
        if not value:
            return
        seen = set() if _seen is None else _seen
        marker = id(value)
        if marker in seen:
            raise ValueError("Circular reference detected")
        seen.add(marker)
        try:
            for item in value:
                validate_json_value(item, seen)
        finally:
            seen.remove(marker)
        return
    if value_type is dict:
        if not value:
            return
        seen = set() if _seen is None else _seen
        marker = id(value)
        if marker in seen:
            raise ValueError("Circular reference detected")
        seen.add(marker)
        try:
            for key, item in value.items():
                if type(key) is not str and not isinstance(key, str):
                    raise TypeError("JSON object keys must be strings")
                validate_json_value(item, seen)
        finally:
            seen.remove(marker)
        return
    if isinstance(value, (str, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Out of range float values are not JSON compliant")
        return
    if isinstance(value, (list, tuple)):
        seen = set() if _seen is None else _seen
        marker = id(value)
        if marker in seen:
            raise ValueError("Circular reference detected")
        seen.add(marker)
        try:
            for item in value:
                validate_json_value(item, seen)
        finally:
            seen.remove(marker)
        return
    if isinstance(value, dict):
        seen = set() if _seen is None else _seen
        marker = id(value)
        if marker in seen:
            raise ValueError("Circular reference detected")
        seen.add(marker)
        try:
            for key, item in value.items():
                if not isinstance(key, str):
                    raise TypeError("JSON object keys must be strings")
                validate_json_value(item, seen)
        finally:
            seen.remove(marker)
        return
    raise TypeError(f"Object of type {value_type.__name__} is not JSON serializable")


class MessageTransport(Protocol):
    async def send(self, request: RpcRequest) -> None: ...

    async def send_many(self, requests: list[RpcRequest]) -> BatchSendResult: ...

    async def receive(self, targets: list[str], peer_id: str | None = None) -> list[RpcRequest]: ...

    async def consume_responses(self, task_ids: list[str]) -> list[RpcResponse]: ...

    async def abandon(self, task_ids: list[str]) -> None: ...

    async def respond(self, request: RpcRequest, response: RpcResponse) -> None: ...


class ActivityWaitableTransport(Protocol):
    """支持事件驱动唤醒的传输层扩展协议。"""

    async def wait_for_activity(
        self,
        timeout: float,
        *,
        include_requests: bool = True,
        pending_task_ids: Collection[str] = (),
    ) -> None: ...


# 兼容现有扩展的类型名称。新实现应使用 MessageTransport。
RpcTransport = MessageTransport
