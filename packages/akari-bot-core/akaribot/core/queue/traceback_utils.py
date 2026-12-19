"""跨进程 RPC 调用栈捕获、拼接与错误诊断格式化工具。"""

from __future__ import annotations

import traceback
from contextvars import ContextVar

from akaribot.core.queue.errors import ERROR_TYPES, RpcError, RpcProtocolError, RpcRemoteError, RpcTimeoutError
from akaribot.core.queue.transport import (
    JsonValue,
    MAX_RPC_TRACEBACK_LENGTH,
    MessageTransport,
    PROTOCOL_VERSION,
    RpcRequest,
    RpcResponse,
)

current_request: ContextVar[RpcRequest | None] = ContextVar("rpc_current_request", default=None)

_RPC_CONTEXT_MARKER = "--- RPC request context ---"
_RPC_CALLER_TRACEBACK_MARKER = "caller traceback (originating process):"


class TracebackMixin:
    """封装 JobQueueBase 的跨进程调用栈截断、错误上下文拼接与响应解码逻辑。"""

    name: str
    transport: MessageTransport

    @staticmethod
    def _truncate_traceback(
        value: str,
        limit: int = MAX_RPC_TRACEBACK_LENGTH,
        marker: str = "\n... traceback truncated ...\n",
    ) -> str:
        if len(value) <= limit:
            return value
        if limit <= len(marker):
            return value[:limit]
        head = (limit - len(marker)) // 2
        tail = limit - len(marker) - head
        return value[:head] + marker + value[-tail:]

    @classmethod
    def _capture_caller_traceback(cls) -> str:
        frames = traceback.format_stack()
        details = "".join(frames[:-2])
        parent = current_request.get()
        if parent is not None and parent.caller_traceback:
            details += (
                "\n--- parent RPC request ---\n"
                f"method: {parent.method}\n"
                f"target: {parent.target}\n"
                f"task_id: {parent.task_id}\n"
                f"{parent.caller_traceback.rstrip()}"
            )
        return cls._truncate_traceback(details)

    @classmethod
    def _format_error_details(
        cls,
        request: RpcRequest,
        remote_traceback: str,
        *,
        caller_traceback: str | None = None,
    ) -> str:
        remote_traceback = remote_traceback.rstrip() if isinstance(remote_traceback, str) else ""
        context_prefix = "\n".join(
            [
                _RPC_CONTEXT_MARKER,
                f"method: {request.method}",
                f"target: {request.target}",
                f"task_id: {request.task_id}",
                f"source_peer_id: {request.source_peer_id or '<unknown>'}",
            ]
        )
        if caller_traceback is None:
            caller_traceback = request.caller_traceback
        caller_traceback = caller_traceback.rstrip() if isinstance(caller_traceback, str) else ""
        caller_label = _RPC_CALLER_TRACEBACK_MARKER

        # 保留请求上下文元信息，将剩余字符限额在远端调用栈与发起进程调用栈之间分配。
        if caller_traceback:
            fixed_context = f"{context_prefix}\n{caller_label}"
            available = MAX_RPC_TRACEBACK_LENGTH - len(fixed_context) - 1
            if remote_traceback:
                available -= 2
            available = max(0, available)
            caller_reserve = min(len(caller_traceback), available // 2 if remote_traceback else available)
            remote_budget = min(len(remote_traceback), available - caller_reserve)
            caller_budget = min(len(caller_traceback), available - remote_budget)
            remote_traceback = cls._truncate_traceback(
                remote_traceback,
                remote_budget,
                "\n... remote traceback truncated ...\n",
            )
            caller_traceback = cls._truncate_traceback(caller_traceback, caller_budget)
            context_details = f"{fixed_context}\n{caller_traceback}"
        else:
            context_details = context_prefix
            remote_budget = MAX_RPC_TRACEBACK_LENGTH - len(context_details) - (2 if remote_traceback else 0)
            remote_traceback = cls._truncate_traceback(
                remote_traceback,
                max(0, remote_budget),
                "\n... remote traceback truncated ...\n",
            )

        details = "\n\n".join(part for part in (remote_traceback, context_details) if part)
        return cls._truncate_traceback(details)

    @staticmethod
    def _has_request_context(request: RpcRequest, details: str) -> bool:
        if not isinstance(details, str) or _RPC_CONTEXT_MARKER not in details:
            return False
        return all(
            field in details
            for field in (
                f"method: {request.method}",
                f"target: {request.target}",
                f"task_id: {request.task_id}",
            )
        )

    @classmethod
    def _remote_traceback_part(cls, request: RpcRequest, details: str) -> str:
        if not cls._has_request_context(request, details):
            return details
        return details.split(f"\n\n{_RPC_CONTEXT_MARKER}", 1)[0].rstrip()

    @classmethod
    def _merge_error_traceback(
        cls,
        request: RpcRequest,
        remote_traceback: str | None,
        *,
        caller_traceback: str | None = None,
    ) -> str:
        remote_traceback = remote_traceback if isinstance(remote_traceback, str) else ""
        if caller_traceback is None:
            caller_traceback = request.caller_traceback
        caller_traceback = caller_traceback if isinstance(caller_traceback, str) else ""
        if remote_traceback and cls._has_request_context(request, remote_traceback):
            # 当前接收方已包含完整诊断信息，但仍使用当前进程捕获的调用栈重建，避免中间环节以截断副本覆盖原始栈信息。
            remote_part = cls._remote_traceback_part(request, remote_traceback)
            if caller_traceback:
                return cls._format_error_details(request, remote_part, caller_traceback=caller_traceback)
            return cls._truncate_traceback(remote_traceback)
        return cls._format_error_details(request, remote_traceback, caller_traceback=caller_traceback)

    @classmethod
    def _annotate_error(
        cls,
        error: RpcError,
        *,
        method: str,
        target: str,
        task_id: str,
        caller_traceback: str | None = None,
    ) -> RpcError:
        error.method = method
        error.target = target
        error.task_id = task_id
        existing_traceback = getattr(error, "traceback", "")
        if caller_traceback is not None and not getattr(error, "caller_traceback", ""):
            error.caller_traceback = caller_traceback
        request = RpcRequest(
            task_id,
            target,
            method,
            None,
            0,
            source_peer_id=cls.name,
            caller_traceback=getattr(error, "caller_traceback", None) or caller_traceback,
        )
        diagnostic_traceback = existing_traceback
        if not isinstance(diagnostic_traceback, str) or not diagnostic_traceback:
            diagnostic_traceback = str(error) or type(error).__name__
        error.traceback = cls._merge_error_traceback(
            request,
            diagnostic_traceback,
            caller_traceback=getattr(error, "caller_traceback", None) or caller_traceback,
        )
        return error

    @classmethod
    def _response_protocol_error(cls, request: RpcRequest, message: str) -> RpcProtocolError:
        caller_traceback = request.caller_traceback if isinstance(request.caller_traceback, str) else ""
        return RpcProtocolError(
            message,
            method=request.method,
            target=request.target,
            task_id=request.task_id,
            traceback=cls._merge_error_traceback(
                request,
                f"RpcProtocolError: {message}",
                caller_traceback=caller_traceback,
            ),
            caller_traceback=caller_traceback,
            remote_traceback="",
        )

    @classmethod
    def _response_tracebacks(cls, request: RpcRequest, error: dict) -> tuple[str, str, str]:
        remote_traceback = error.get("traceback", "")
        request_caller_traceback = request.caller_traceback if isinstance(request.caller_traceback, str) else ""
        response_caller_traceback = error.get("caller_traceback")
        if response_caller_traceback is None or response_caller_traceback == "":
            caller_traceback = request_caller_traceback
        else:
            caller_traceback = response_caller_traceback
        if (
            not isinstance(remote_traceback, str)
            or len(remote_traceback) > MAX_RPC_TRACEBACK_LENGTH
            or not isinstance(caller_traceback, str)
            or len(caller_traceback) > MAX_RPC_TRACEBACK_LENGTH
        ):
            raise cls._response_protocol_error(request, "Invalid RPC response traceback.")
        details = cls._merge_error_traceback(
            request,
            remote_traceback,
            caller_traceback=caller_traceback,
        )
        pure_remote_traceback = cls._remote_traceback_part(request, remote_traceback)
        return pure_remote_traceback, caller_traceback, details

    @classmethod
    def _decode_response(cls, request: RpcRequest, response: RpcResponse) -> JsonValue:
        context = {"method": request.method, "target": request.target, "task_id": request.task_id}
        envelope = response.envelope
        request_caller_traceback = request.caller_traceback if isinstance(request.caller_traceback, str) else ""
        if response.status == "timeout":
            if not isinstance(envelope, dict) or envelope.get("rpc") != PROTOCOL_VERSION:
                raise RpcTimeoutError(
                    "The remote request expired.",
                    traceback=cls._merge_error_traceback(
                        request,
                        "RpcTimeoutError: The remote request expired.",
                        caller_traceback=request_caller_traceback,
                    ),
                    caller_traceback=request_caller_traceback,
                    remote_traceback="",
                    **context,
                )
            error = envelope.get("error")
            if not isinstance(error, dict):
                raise RpcTimeoutError(
                    "The remote request expired.",
                    traceback=cls._merge_error_traceback(
                        request,
                        "RpcTimeoutError: The remote request expired.",
                        caller_traceback=request_caller_traceback,
                    ),
                    caller_traceback=request_caller_traceback,
                    remote_traceback="",
                    **context,
                )
            remote_traceback, caller_traceback, details = cls._response_tracebacks(request, error)
            if not remote_traceback:
                details = cls._merge_error_traceback(
                    request,
                    f"{error.get('type', 'RpcTimeoutError')}: {error.get('message', 'The remote request expired.')}",
                    caller_traceback=caller_traceback,
                )
            raise RpcTimeoutError(
                str(error.get("message", "The remote request expired.")),
                remote_type=str(error.get("type", "")),
                traceback=details,
                caller_traceback=caller_traceback,
                remote_traceback=remote_traceback,
                **context,
            )
        if not isinstance(envelope, dict) or envelope.get("rpc") != PROTOCOL_VERSION:
            raise cls._response_protocol_error(request, "Invalid RPC response envelope.")
        if response.status == "done" and "value" in envelope:
            return envelope["value"]
        error = envelope.get("error")
        if response.status != "failed" or not isinstance(error, dict):
            raise cls._response_protocol_error(request, "Invalid RPC response status or error.")
        error_code = error.get("code")
        if not isinstance(error_code, str):
            raise cls._response_protocol_error(request, "Invalid RPC response error code.")
        error_type = ERROR_TYPES.get(error_code, RpcRemoteError)
        remote_traceback, caller_traceback, details = cls._response_tracebacks(request, error)
        if not remote_traceback:
            details = cls._merge_error_traceback(
                request,
                f"{error.get('type', error_type.__name__)}: {error.get('message', 'Remote RPC failed.')}",
                caller_traceback=caller_traceback,
            )
        raise error_type(
            str(error.get("message", "Remote RPC failed.")),
            remote_type=str(error.get("type", "")),
            traceback=details,
            caller_traceback=caller_traceback,
            remote_traceback=remote_traceback,
            **context,
        )

    @classmethod
    async def _finish_error(
        cls,
        request: RpcRequest,
        error: RpcError,
        remote_type: str = "",
        traceback_details: str = "",
    ) -> None:
        error_payload: dict[str, JsonValue] = {
            "code": error.code,
            "type": remote_type or type(error).__name__,
            "message": str(error),
        }
        if traceback_details:
            error_payload["traceback"] = cls._merge_error_traceback(
                request,
                traceback_details,
                caller_traceback=request.caller_traceback,
            )
        else:
            error_payload["traceback"] = cls._merge_error_traceback(
                request,
                f"{type(error).__name__}: {error}",
                caller_traceback=request.caller_traceback,
            )
        await cls.transport.respond(
            request,
            RpcResponse(
                request.task_id,
                "timeout" if isinstance(error, RpcTimeoutError) else "failed",
                {
                    "rpc": PROTOCOL_VERSION,
                    "error": error_payload,
                },
            ),
        )
