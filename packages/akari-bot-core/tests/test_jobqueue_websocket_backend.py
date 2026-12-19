"""WebSocket JobQueue 完整后端测试。"""

import asyncio
import json
import os
import subprocess
import sys
import time
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import orjson
from websockets.asyncio.client import connect as ws_connect
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.frames import Close

import akaribot.core.client.init as client_init_module
from akaribot.core.config.jobqueue import JobQueueConfig, JobQueueSecretConfig
from akaribot.core.queue.base import current_peer, JobQueueBase
from akaribot.core.queue.errors import RpcProtocolError, RpcUnavailableError
from akaribot.core.queue.peer import PeerSelector, ServiceRoute, SignalContext
from akaribot.core.queue.server import JobQueueServer
from akaribot.core.queue.websocket import (
    WebSocketHub,
    WebSocketJobQueueBackend,
    WebSocketSettings,
)
from akaribot.core.queue.transport import RpcRequest
from akaribot.testing import func_case, Tester
from akaribot.testing.mock.config import mock_config
from akaribot.testing.timing import TIME_SCALE

# 每次连接均会新建 `httpx` 客户端（包含 `SSLContext`），低速环境下单次握手可达秒级，统一按 `TIME_SCALE` 调整超时上限。
_WS_TIMEOUT_SECONDS = 3 * TIME_SCALE
_WS_WAIT_SECONDS = 10 * TIME_SCALE
# 延长心跳间隔，避免 keepalive ping 超时干扰通信用例。
_WS_HEARTBEAT_SECONDS = 30


async def _wait_until(predicate, timeout: float, message: str) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while not predicate():
        if asyncio.get_running_loop().time() >= deadline:
            raise AssertionError(message)
        await asyncio.sleep(0.001)


async def _wait_control_plane_idle(
    hub: WebSocketHub,
    peers: list[type[JobQueueBase]],
    timeout: float,
) -> None:
    # 等待其他节点的 `ready`/`welcome` 握手与处理任务完成，避免与用例投递争用出站槽位。
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        async with hub._lock:
            pending = {"deliveries": len(hub.deliveries)}
        pending["commands"] = sum(len(peer.backend.connection.commands) for peer in peers)
        pending["handlers"] = sum(len(peer._process_tasks) for peer in peers)
        if not any(pending.values()):
            return
        if asyncio.get_running_loop().time() >= deadline:
            raise AssertionError(f"WebSocket control plane did not become idle within {timeout:.1f}s: {pending}")
        await asyncio.sleep(0.001)


@asynccontextmanager
async def _websocket_peers(
    count: int = 2,
    *,
    token: str = "test-token",
    queue_size: int = 1000,
    hub_queue_size: int | None = None,
    max_message_bytes: int = 1048576,
    hub: WebSocketHub | None = None,
):
    owns_hub = hub is None
    if hub is None:
        hub_settings = WebSocketSettings(
            url="ws://127.0.0.1:0/jobqueue",
            token=token,
            queue_size=queue_size if hub_queue_size is None else hub_queue_size,
            max_message_bytes=max_message_bytes,
            command_timeout=_WS_TIMEOUT_SECONDS,
            heartbeat_seconds=_WS_HEARTBEAT_SECONDS,
        )
        hub = WebSocketHub(hub_settings)
        await hub.start()
    else:
        token = hub.settings.token
        queue_size = hub.settings.queue_size
        max_message_bytes = hub.settings.max_message_bytes
    peers = []
    pollers = []
    try:
        client_settings = WebSocketSettings(
            url=hub.url,
            token=token,
            queue_size=queue_size,
            max_message_bytes=max_message_bytes,
            command_timeout=_WS_TIMEOUT_SECONDS,
            heartbeat_seconds=_WS_HEARTBEAT_SECONDS,
        )
        for index in range(count):

            class WebSocketPeer(JobQueueBase):
                name = f"WEBSOCKET-{index}-{uuid4()}"
                POLL_INTERVAL_SECONDS = 0.001
                backend = WebSocketJobQueueBackend(client_settings)

            WebSocketPeer.configure_peer(
                role="test",
                service="websocket-workers" if index else "websocket-controller",
                node_id=f"websocket-node-{index}",
                capabilities=["rpc", "signals"],
            )
            peers.append(WebSocketPeer)
        pollers = [asyncio.create_task(peer.check_job_queue()) for peer in peers]
        await asyncio.gather(*(peer.wait_ready(timeout=_WS_WAIT_SECONDS) for peer in peers))
        # `wait_ready` 仅保证各节点已注册，`ready`/`welcome` 握手消息可能仍在处理任务或 Hub 出站队列中。
        await _wait_control_plane_idle(hub, peers, _WS_WAIT_SECONDS)
        yield hub, peers
    finally:
        for peer in peers:
            if peer.backend.ready:
                await peer.begin_shutdown()
        await asyncio.gather(*(peer.cancel_process_tasks() for peer in peers), return_exceptions=True)
        for poller in pollers:
            poller.cancel()
        await asyncio.gather(*pollers, return_exceptions=True)
        await asyncio.gather(*(peer.backend.close() for peer in peers), return_exceptions=True)
        if owns_hub:
            await hub.close()
        else:
            # 共享 Hub 时等待断开连接后的清理完成并移除节点记录，确保后续用例在空白节点目录下运行。
            peer_names = {peer.name for peer in peers}
            async with asyncio.timeout(2):
                while any(name in hub.connections for name in peer_names):
                    await asyncio.sleep(0.001)
            async with hub._lock:
                for name in peer_names:
                    hub.peers.pop(name, None)
                hub.deliveries.clear()


async def _test_websocket_roundtrip_nested_callback_and_bound_identity(shared_hub: WebSocketHub | None = None):
    async with _websocket_peers(hub=shared_hub) as (_, peers):
        caller, receiver = peers

        @caller.register("websocket.callback")
        async def callback(payload):
            return payload + 1

        @receiver.register("websocket.outer")
        async def outer(payload):
            assert current_peer.get() is receiver
            return await receiver.call(caller.name, "websocket.callback", payload, timeout=1)

        @receiver.on_signal("websocket.source")
        async def source(context: SignalContext, payload):
            return context.source_peer_id

        result = await caller.call(receiver.name, "websocket.outer", 8, timeout=_WS_TIMEOUT_SECONDS)
        report = await caller.gather_signal(
            "websocket.source", None, PeerSelector.peer(receiver.name), timeout=_WS_TIMEOUT_SECONDS
        )
        return result == 9 and report.results[receiver.name][0] == caller.name


async def _test_websocket_signal_fanout_and_service_anycast(shared_hub: WebSocketHub | None = None):
    async with _websocket_peers(3, hub=shared_hub) as (_, peers):
        controller, worker_a, worker_b = peers
        received = {worker_a.name: 0, worker_b.name: 0}

        for worker in (worker_a, worker_b):

            @worker.register("websocket.worker")
            async def worker_rpc(payload, *, bound_worker=worker):
                return bound_worker.name

            @worker.on_signal("websocket.invalidate")
            async def handler(context, payload, *, bound_worker=worker):
                received[bound_worker.name] += 1
                return context.target_peer_id

        report = await controller.gather_signal(
            "websocket.invalidate",
            {"version": 1},
            PeerSelector.service("websocket-workers"),
            timeout=_WS_TIMEOUT_SECONDS,
        )
        routed = {
            await controller.call("websocket-workers", "websocket.worker", None, timeout=_WS_TIMEOUT_SECONDS)
            for _ in range(4)
        }
        return (
            received == {worker_a.name: 1, worker_b.name: 1}
            and not report.errors
            and set(report.results) == {worker_a.name, worker_b.name}
            and routed == {worker_a.name, worker_b.name}
        )


async def _test_websocket_disconnect_wakes_outstanding_call(shared_hub: WebSocketHub | None = None):
    async with _websocket_peers(hub=shared_hub) as (_, peers):
        caller, receiver = peers
        started = asyncio.Event()

        @receiver.register("websocket.hang")
        async def hang(payload):
            started.set()
            await asyncio.Event().wait()

        call = asyncio.create_task(caller.call(receiver.name, "websocket.hang", None, timeout=_WS_TIMEOUT_SECONDS))
        await asyncio.wait_for(started.wait(), _WS_TIMEOUT_SECONDS)
        await receiver.backend.close()
        try:
            await asyncio.wait_for(call, _WS_TIMEOUT_SECONDS)
            return False
        except RpcUnavailableError:
            return not caller._pending


def _test_websocket_settings_use_mode_and_url_as_single_source():
    with (
        mock_config(
            JobQueueConfig,
            jobqueue_websocket_mode=" EMBEDDED ",
            jobqueue_websocket_url=" ws://localhost:8766 ",
        ),
        mock_config(JobQueueSecretConfig, jobqueue_websocket_token=""),
    ):
        settings = WebSocketSettings.from_config()
    if (
        settings.mode != "embedded"
        or not settings.embedded
        or settings.url != "ws://localhost:8766/jobqueue"
        or settings.bind_host != "localhost"
        or settings.bind_port != 8766
        or settings.path != "/jobqueue"
    ):
        return False

    external = WebSocketSettings(mode="external", url="wss://queue.example.com/ws", token="secret")
    if external.embedded or external.bind_host != "queue.example.com" or external.bind_port != 443:
        return False

    invalid_settings = (
        {"mode": "automatic"},
        {"url": "ws://127.0.0.1:not-a-port/jobqueue"},
        {"url": "ws://user:password@127.0.0.1:8765/jobqueue"},
        {"url": "ws://127.0.0.1:8765/jobqueue#fragment"},
        {"mode": "embedded", "url": "wss://127.0.0.1:8765/jobqueue"},
        {"mode": "embedded", "url": "ws://0.0.0.0:8765/jobqueue", "token": "secret"},
        {"mode": "external", "url": "ws://queue.example.com/jobqueue", "token": "secret"},
    )
    for kwargs in invalid_settings:
        try:
            WebSocketSettings(**kwargs)
            return False
        except (TypeError, ValueError):
            pass

    with (
        mock_config(
            JobQueueConfig,
            jobqueue_websocket_mode="embedded",
            jobqueue_websocket_url="ws://127.0.0.1:0/jobqueue",
        ),
        mock_config(JobQueueSecretConfig, jobqueue_websocket_token=""),
    ):
        try:
            WebSocketSettings.from_config()
            return False
        except ValueError:
            return True


async def _test_websocket_authentication_and_remote_token_requirement(shared_hub: WebSocketHub | None = None):
    try:
        WebSocketSettings(mode="external", url="ws://example.com/jobqueue", token="")
        return False
    except ValueError:
        pass
    owns_hub = shared_hub is None
    hub = (
        WebSocketHub(WebSocketSettings(url="ws://127.0.0.1:0/jobqueue", token="correct", command_timeout=0.5))
        if shared_hub is None
        else shared_hub
    )
    if owns_hub:
        await hub.start()
    backend = WebSocketJobQueueBackend(WebSocketSettings(url=hub.url, token="incorrect", command_timeout=0.5))
    identity = None

    class AuthenticationPeer(JobQueueBase):
        name = f"AUTH-{uuid4()}"

    AuthenticationPeer.configure_backend(backend)
    identity = AuthenticationPeer.configure_peer(role="test", service="auth", node_id="auth-node")
    try:
        await backend.start(identity)
        return False
    except Exception:
        return not backend.ready
    finally:
        await backend.close()
        if owns_hub:
            await hub.close()


async def _test_websocket_duplicate_identity_rejected(shared_hub: WebSocketHub | None = None):
    async with _websocket_peers(hub=shared_hub) as (hub, peers):
        caller, receiver = peers

        @receiver.register("websocket.echo")
        async def echo(payload):
            return payload

        duplicate = WebSocketJobQueueBackend(receiver.backend.settings)
        try:
            try:
                await duplicate.start(receiver.identity)
                return False
            except Exception:
                pass
            if duplicate.ready or hub.connections.get(receiver.name) is None:
                return False
        finally:
            await duplicate.close()
        return await caller.call(receiver.name, "websocket.echo", 3, timeout=_WS_TIMEOUT_SECONDS) == 3


async def _test_websocket_outbound_backpressure():
    async with _websocket_peers(hub_queue_size=1) as (hub, peers):
        caller, receiver = peers
        connection = hub.connections[receiver.name]
        await _wait_until(connection.outbound.empty, _WS_TIMEOUT_SECONDS, "Hub outbound queue was not empty")
        sender_task = connection.sender_task
        sender_task.cancel()
        await asyncio.gather(sender_task, return_exceptions=True)
        try:
            accepted = await caller.emit_signal(
                "websocket.backpressure", None, PeerSelector.peer(receiver.name), timeout=_WS_TIMEOUT_SECONDS
            )
            rejected = await caller.emit_signal(
                "websocket.backpressure", None, PeerSelector.peer(receiver.name), timeout=_WS_TIMEOUT_SECONDS
            )
            return (
                receiver.name in accepted.deliveries
                and receiver.name in rejected.errors
                and "backpressure" in rejected.errors[receiver.name].lower()
            )
        finally:
            connection.sender_task = asyncio.create_task(hub._sender(connection))
            await _wait_until(
                connection.outbound.empty, _WS_TIMEOUT_SECONDS, "Hub outbound queue did not drain after resume"
            )


async def _test_websocket_frame_size_limit_cleans_waiter():
    async with _websocket_peers(max_message_bytes=2048) as (hub, peers):
        caller, receiver = peers

        @receiver.register("websocket.large")
        async def large(payload):
            return payload

        try:
            await caller.call(receiver.name, "websocket.large", "x" * 4096, timeout=_WS_TIMEOUT_SECONDS)
            return False
        except RpcProtocolError as exc:
            # 节点的 `ready`/`welcome` 信号可能仍在同一 Hub 中异步结束。此处仅验证超限调用
            # 自身未残留等待方或投递任务，避免将无关生命周期投递误判定为泄漏。
            return not caller._pending and exc.task_id not in hub.deliveries


async def _test_websocket_expired_delivery_is_released(shared_hub: WebSocketHub | None = None):
    async with _websocket_peers(hub=shared_hub) as (hub, peers):
        caller, receiver = peers
        receiver.pause_event.clear()
        request = RpcRequest(
            task_id=str(uuid4()),
            target=receiver.name,
            method="websocket.never-consumed",
            payload=None,
            deadline=time.time() + 0.01,
            source_peer_id=caller.name,
        )
        await caller.transport.send(request)
        await asyncio.sleep(0.02)
        async with hub._lock:
            hub._expire_locked()
        async with asyncio.timeout(_WS_WAIT_SECONDS):
            while not (responses := await caller.transport.consume_responses([request.task_id])):
                await asyncio.sleep(0.001)
        receiver.pause_event.set()
        return responses[0].status == "timeout" and request.task_id not in hub.deliveries


async def _test_websocket_independent_process_roundtrip(shared_hub: WebSocketHub | None = None):
    owns_hub = shared_hub is None
    if shared_hub is None:
        token = "process-test-token"
        hub = WebSocketHub(
            WebSocketSettings(
                url="ws://127.0.0.1:0/jobqueue",
                token=token,
                command_timeout=2,
                heartbeat_seconds=2,
            )
        )
        await hub.start()
    else:
        hub = shared_hub
        token = hub.settings.token
    worker = Path(__file__).resolve().parent / "helpers" / "websocket_rpc_worker.py"
    environment = {**os.environ, "CI": "1", "PYTHONIOENCODING": "UTF-8"}
    processes = []
    try:
        server = await asyncio.create_subprocess_exec(
            sys.executable,
            str(worker),
            hub.url,
            "WS-RPC-B",
            token,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=environment,
        )
        processes.append(server)
        async with asyncio.timeout(15):
            while True:
                line = await server.stdout.readline()
                if not line:
                    raise AssertionError((await server.stderr.read()).decode("utf-8", errors="replace"))
                if line.strip() == b"WS_RPC_READY":
                    break
        caller = await asyncio.create_subprocess_exec(
            sys.executable,
            str(worker),
            hub.url,
            "WS-RPC-A",
            token,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=environment,
        )
        processes.append(caller)
        caller_output, server_output = await asyncio.wait_for(
            asyncio.gather(caller.communicate(), server.communicate()), timeout=35
        )
        for process, output in ((caller, caller_output), (server, server_output)):
            if process.returncode != 0:
                raise AssertionError(b"\n".join(output).decode("utf-8", errors="replace"))
        return (
            b'"websocket_rpc_process": "passed"' in caller_output[0]
            and b'"signals": "passed"' in caller_output[0]
            and b'"callbacks": 7' in caller_output[0]
        )
    finally:
        for process in processes:
            if process.returncode is None:
                process.kill()
        await asyncio.gather(*(process.wait() for process in processes), return_exceptions=True)
        if owns_hub:
            await hub.close()


async def _test_websocket_event_driven_wakeup_and_single_encode(shared_hub: WebSocketHub | None = None):
    owns_hub = shared_hub is None
    hub = (
        WebSocketHub(
            WebSocketSettings(
                url="ws://127.0.0.1:0/jobqueue",
                token="wakeup-token",
                command_timeout=_WS_TIMEOUT_SECONDS,
                heartbeat_seconds=_WS_HEARTBEAT_SECONDS,
            )
        )
        if shared_hub is None
        else shared_hub
    )
    if owns_hub:
        await hub.start()
    settings = WebSocketSettings(
        url=hub.url,
        token=hub.settings.token,
        queue_size=hub.settings.queue_size,
        max_message_bytes=hub.settings.max_message_bytes,
        command_timeout=_WS_TIMEOUT_SECONDS,
        heartbeat_seconds=_WS_HEARTBEAT_SECONDS,
    )
    peers = []
    pollers = []
    try:
        for index in range(2):
            # 保持默认 100 ms 轮询周期，验证事件驱动唤醒无需等待轮询间隔。
            class DefaultPollPeer(JobQueueBase):
                name = f"WS-EVENT-{index}-{uuid4()}"
                backend = WebSocketJobQueueBackend(settings)

            DefaultPollPeer.configure_peer(
                role="test",
                service="ws-event-workers" if index else "ws-event-caller",
                node_id=f"ws-event-node-{index}",
            )
            peers.append(DefaultPollPeer)
        caller, receiver = peers

        @receiver.register("websocket.fast")
        async def fast(payload):
            return payload

        pollers = [asyncio.create_task(peer.check_job_queue()) for peer in peers]
        await asyncio.gather(*(peer.wait_ready(timeout=_WS_WAIT_SECONDS) for peer in peers))
        await _wait_control_plane_idle(hub, peers, _WS_WAIT_SECONDS)

        # 预热 1 次后连续执行 5 次串行 RPC。若回退至 100 ms 轮询，5 次往返至少需要约 1000 ms。
        assert await caller.call(receiver.name, "websocket.fast", "warmup", timeout=_WS_TIMEOUT_SECONDS) == "warmup"
        dumps_count = 0
        original_dumps = orjson.dumps

        def counting_dumps(*args, **kwargs):
            nonlocal dumps_count
            dumps_count += 1
            return original_dumps(*args, **kwargs)

        started = time.perf_counter()
        with patch("akaribot.core.queue.websocket.orjson.dumps", side_effect=counting_dumps):
            for seq in range(5):
                assert await caller.call(
                    receiver.name, "websocket.fast", {"seq": seq}, timeout=_WS_TIMEOUT_SECONDS
                ) == {"seq": seq}
        elapsed = time.perf_counter() - started
        # 每次往返仅编码 5 帧（`send_many` 命令、Hub 转发请求、`command_result` 响应、响应帧、Hub 转发响应）。
        return elapsed < 0.25 * TIME_SCALE and dumps_count == 25
    finally:
        for peer in peers:
            if peer.backend.ready:
                await peer.begin_shutdown()
        await asyncio.gather(*(peer.cancel_process_tasks() for peer in peers), return_exceptions=True)
        for poller in pollers:
            poller.cancel()
        await asyncio.gather(*pollers, return_exceptions=True)
        await asyncio.gather(*(peer.backend.close() for peer in peers), return_exceptions=True)
        if owns_hub:
            await hub.close()
        else:
            peer_names = {peer.name for peer in peers}
            async with asyncio.timeout(2):
                while any(name in hub.connections for name in peer_names):
                    await asyncio.sleep(0.001)
            async with hub._lock:
                for name in peer_names:
                    hub.peers.pop(name, None)
                hub.deliveries.clear()


async def _test_websocket_peer_states_cache_and_invalidation(shared_hub: WebSocketHub | None = None):
    async with _websocket_peers(hub=shared_hub) as (_, peers):
        caller, receiver = peers
        await _wait_until(
            lambda: (
                receiver.name in caller.backend.connection.peer_states
                and caller.backend.connection.peer_states[receiver.name].state == "ready"
            ),
            _WS_TIMEOUT_SECONDS,
            "Caller did not receive peer_state ready broadcast",
        )

        command_calls = 0
        original_command = caller.backend.connection._command_encoded

        async def counting_command(operation: str, command_id: str, payload: bytes):
            nonlocal command_calls
            command_calls += 1
            return await original_command(operation, command_id, payload)

        with patch.object(caller.backend.connection, "_command_encoded", side_effect=counting_command):
            found = await caller.registry.lookup(receiver.name)
            resolved = await caller.registry.resolve(PeerSelector.peer(receiver.name))
            routed = await caller.registry.select_route(ServiceRoute("websocket-workers", "key-1", role="test"))

            # 使用当前节点的 WebSocket 注册表检验服务端目标可用性缓存命中路径。
            with patch.object(JobQueueServer, "registry", caller.registry):
                await JobQueueServer.ensure_target_available(receiver.name)
                await JobQueueServer.ensure_target_available("websocket-workers")

            if (
                found is None
                or found.peer_id != receiver.name
                or [record.peer_id for record in resolved] != [receiver.name]
                or routed is None
                or routed.peer_id != receiver.name
                or command_calls != 0
            ):
                return False

            # 模拟缓存租约过期后必须回退至 Hub 查询并刷新本地租约。
            stale_record = replace(
                caller.backend.connection.peer_states[receiver.name],
                lease_until=datetime.now(UTC) - timedelta(seconds=1),
            )
            caller.backend.connection.peer_states[receiver.name] = stale_record
            refreshed = await caller.registry.lookup(receiver.name)
            if refreshed is None or command_calls != 1:
                return False

        # 对端断开连接后，Hub 广播 `stopped` 状态使本地缓存立即失效。
        await receiver.backend.close()
        await _wait_until(
            lambda: (
                caller.backend.connection.peer_states.get(receiver.name) is not None
                and caller.backend.connection.peer_states[receiver.name].state == "stopped"
            ),
            _WS_TIMEOUT_SECONDS,
            "Caller did not receive peer_state stopped broadcast",
        )
        with patch.object(JobQueueServer, "registry", caller.registry):
            try:
                await JobQueueServer.ensure_target_available(receiver.name)
                return False
            except RpcUnavailableError:
                return True


async def _test_websocket_oversized_traceback_truncates_to_fit():
    async with _websocket_peers(max_message_bytes=2048) as (_, peers):
        caller, receiver = peers

        @receiver.register("websocket.trace-fit")
        async def trace_fit(payload):
            return payload

        with patch.object(caller, "_capture_caller_traceback", return_value="T" * 4096):
            result = await caller.call(receiver.name, "websocket.trace-fit", {"ok": True}, timeout=_WS_TIMEOUT_SECONDS)
        return result == {"ok": True}


async def _test_websocket_hub_startup_skips_fastapi_and_uvicorn():
    script = (
        "import asyncio, json, sys\n"
        "from akaribot.core.queue.websocket import WebSocketHub, WebSocketSettings\n"
        "async def main():\n"
        "    hub = WebSocketHub(WebSocketSettings(url='ws://127.0.0.1:0/jobqueue', token='t'))\n"
        "    await hub.start()\n"
        "    info = {'port': hub.port, 'url_eq': hub.url == hub.bound_url}\n"
        "    await hub.close()\n"
        "    return info\n"
        "info = asyncio.run(main())\n"
        "info['fastapi'] = 'fastapi' in sys.modules\n"
        "info['uvicorn'] = 'uvicorn' in sys.modules\n"
        "info['httpx'] = 'httpx' in sys.modules\n"
        "print(json.dumps(info))\n"
    )
    proc = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=30)
    if proc.returncode != 0:
        raise AssertionError(proc.stderr or proc.stdout)
    payload = json.loads(proc.stdout)
    if not (
        payload["port"] > 0
        and payload["url_eq"]
        and not payload["fastapi"]
        and not payload["uvicorn"]
        and not payload["httpx"]
    ):
        return False

    # 验证无效路径请求返回 404 状态码。
    hub = WebSocketHub(
        WebSocketSettings(
            url="ws://127.0.0.1:0/jobqueue",
            token="path-check-token",
            command_timeout=_WS_TIMEOUT_SECONDS,
            heartbeat_seconds=_WS_HEARTBEAT_SECONDS,
        )
    )
    await hub.start()
    try:
        wrong_url = f"ws://127.0.0.1:{hub.port}/other"
        try:
            async with ws_connect(wrong_url, proxy=None):
                return False
        except InvalidStatus as exc:
            return exc.response.status_code == 404
    finally:
        await hub.close()


async def _test_websocket_transient_disconnect_reconnects_and_recovers():
    token = "reconnect-token"
    hub = WebSocketHub(
        WebSocketSettings(
            url="ws://127.0.0.1:0/jobqueue",
            token=token,
            command_timeout=_WS_TIMEOUT_SECONDS,
            heartbeat_seconds=_WS_HEARTBEAT_SECONDS,
        )
    )
    await hub.start()
    bound_port = hub.port
    hub_url = hub.url
    client_settings = WebSocketSettings(
        url=hub_url,
        token=token,
        command_timeout=_WS_TIMEOUT_SECONDS,
        heartbeat_seconds=_WS_HEARTBEAT_SECONDS,
    )
    peers = []
    pollers = []
    hub_restarted: WebSocketHub | None = None
    try:
        for index in range(2):

            class ReconnectPeer(JobQueueBase):
                name = f"WS-RECONNECT-{index}-{uuid4()}"
                POLL_INTERVAL_SECONDS = 0.005
                backend = WebSocketJobQueueBackend(client_settings)

            ReconnectPeer.backend.connection.RECONNECT_INITIAL_DELAY = 0.02
            ReconnectPeer.backend.connection.RECONNECT_MAX_DELAY = 0.08
            ReconnectPeer.configure_peer(
                role="test",
                service="ws-reconnect-workers" if index else "ws-reconnect-caller",
                node_id=f"ws-reconnect-node-{index}",
            )
            peers.append(ReconnectPeer)
        caller, receiver = peers
        hang_started = asyncio.Event()

        @receiver.register("websocket.recover")
        async def recover(payload):
            return payload

        @receiver.register("websocket.hang-before-restart")
        async def hang_before_restart(payload):
            hang_started.set()
            await asyncio.Event().wait()

        pollers = [asyncio.create_task(peer.check_job_queue()) for peer in peers]
        await asyncio.gather(*(peer.wait_ready(timeout=_WS_WAIT_SECONDS) for peer in peers))
        await _wait_control_plane_idle(hub, peers, _WS_WAIT_SECONDS)
        if await caller.call(receiver.name, "websocket.recover", 1, timeout=_WS_TIMEOUT_SECONDS) != 1:
            return False

        # 模拟 Hub 重启。执行中的调用应立即抛出 `RpcUnavailableError`，客户端进入指数退避重连。
        inflight = asyncio.create_task(
            caller.call(receiver.name, "websocket.hang-before-restart", None, timeout=_WS_TIMEOUT_SECONDS)
        )
        await asyncio.wait_for(hang_started.wait(), _WS_TIMEOUT_SECONDS)
        await hub.close()
        try:
            await asyncio.wait_for(inflight, _WS_TIMEOUT_SECONDS)
            return False
        except RpcUnavailableError:
            pass

        # 同端口重新启动 Hub，双方应自动重连、重新注册并恢复双向 RPC。
        hub_restarted = WebSocketHub(
            WebSocketSettings(
                url=f"ws://127.0.0.1:{bound_port}/jobqueue",
                token=token,
                command_timeout=_WS_TIMEOUT_SECONDS,
                heartbeat_seconds=_WS_HEARTBEAT_SECONDS,
            )
        )
        await hub_restarted.start()
        await _wait_until(
            lambda: (
                caller.backend.ready
                and receiver.backend.ready
                and receiver.name in caller.backend.connection.peer_states
                and caller.backend.connection.peer_states[receiver.name].state == "ready"
            ),
            _WS_WAIT_SECONDS,
            "Peers did not reconnect and re-register after Hub restart",
        )
        recovered = await caller.call(receiver.name, "websocket.recover", 42, timeout=_WS_TIMEOUT_SECONDS)
        if recovered != 42:
            return False

        # 收到致命策略关闭码 1008 时必须立即中止重连，避免死循环。
        fatal_peer_conn = caller.backend.connection
        result = await fatal_peer_conn._reconnect(ConnectionClosed(Close(1008, "Authentication failed"), None))
        return result is False
    finally:
        for peer in peers:
            if peer.backend.ready:
                await peer.begin_shutdown()
        await asyncio.gather(*(peer.cancel_process_tasks() for peer in peers), return_exceptions=True)
        for poller in pollers:
            poller.cancel()
        await asyncio.gather(*pollers, return_exceptions=True)
        await asyncio.gather(*(peer.backend.close() for peer in peers), return_exceptions=True)
        await hub.close()
        if hub_restarted is not None:
            await hub_restarted.close()


async def _test_client_check_queue_backoff_and_healthy_reset():
    recorded_sleeps: list[float] = []
    fake_clock = 0.0
    attempts = 0

    async def fake_check_job_queue():
        nonlocal attempts, fake_clock
        attempts += 1
        if attempts == 4:
            # 模拟节点稳定运行超过重置阈值后发生偶发异常。
            fake_clock += client_init_module.QUEUE_HEALTHY_RESET_SECONDS + 1.0
        raise RuntimeError(f"transient failure #{attempts}")

    async def fake_sleep(seconds: float):
        recorded_sleeps.append(seconds)
        if len(recorded_sleeps) >= 5:
            raise asyncio.CancelledError

    with (
        patch.object(client_init_module.JobQueueClient, "check_job_queue", new=fake_check_job_queue),
        patch.object(client_init_module.asyncio, "sleep", new=fake_sleep),
        patch.object(client_init_module.time, "monotonic", side_effect=lambda: fake_clock),
        patch.object(client_init_module.random, "uniform", return_value=0.0),
        patch.object(client_init_module.Logger, "exception"),
    ):
        try:
            await client_init_module.check_queue()
        except asyncio.CancelledError:
            pass

    base = client_init_module.QUEUE_RESTART_DELAY
    factor = client_init_module.QUEUE_RESTART_BACKOFF_FACTOR
    expected = [base, base * factor, base * (factor**2), base, base * factor]
    return len(recorded_sleeps) == len(expected) and all(
        abs(actual - target) < 1e-9 for actual, target in zip(recorded_sleeps, expected)
    )


@func_case
async def test_jobqueue_websocket_backend(tester: Tester):
    shared_hub = WebSocketHub(
        WebSocketSettings(
            url="ws://127.0.0.1:0/jobqueue",
            token="test-token",
            queue_size=1000,
            max_message_bytes=1048576,
            command_timeout=_WS_TIMEOUT_SECONDS,
            heartbeat_seconds=_WS_HEARTBEAT_SECONDS,
        )
    )
    await shared_hub.start()
    try:
        await tester.test(
            partial(_test_websocket_roundtrip_nested_callback_and_bound_identity, shared_hub),
            "WebSocket 双向 RPC、反向调用与连接身份绑定",
        )
        await tester.test(
            partial(_test_websocket_signal_fanout_and_service_anycast, shared_hub),
            "WebSocket 逐实例信号与同服务任播",
        )
        await tester.test(
            partial(_test_websocket_disconnect_wakes_outstanding_call, shared_hub),
            "WebSocket 目标断开连接立即唤醒调用方",
        )
        await tester.test(
            _test_websocket_settings_use_mode_and_url_as_single_source,
            "WebSocket 部署模式与统一 URL 配置解析",
        )
        await tester.test(
            partial(_test_websocket_authentication_and_remote_token_requirement, shared_hub),
            "WebSocket 鉴权及远程连接安全约束",
        )
        await tester.test(
            partial(_test_websocket_duplicate_identity_rejected, shared_hub),
            "WebSocket 重复身份拒绝",
        )
        await tester.test(
            _test_websocket_outbound_backpressure,
            "WebSocket 有界出站队列反压",
        )
        await tester.test(
            _test_websocket_frame_size_limit_cleans_waiter,
            "WebSocket 帧大小限制与等待方清理",
        )
        await tester.test(
            partial(_test_websocket_expired_delivery_is_released, shared_hub),
            "WebSocket 过期投递关联释放与超时响应",
        )
        await tester.test(
            partial(_test_websocket_independent_process_roundtrip, shared_hub),
            "WebSocket 独立进程发现、信号、RPC 与反向调用",
        )
        await tester.test(
            partial(_test_websocket_event_driven_wakeup_and_single_encode, shared_hub),
            "WebSocket 事件驱动低延迟唤醒与单次编码复用",
        )
        await tester.test(
            partial(_test_websocket_peer_states_cache_and_invalidation, shared_hub),
            "WebSocket 本地节点状态缓存命中与断开连接失效",
        )
        await tester.test(
            _test_websocket_oversized_traceback_truncates_to_fit,
            "WebSocket 超长调用栈自动截断并满足帧上限",
        )
        await tester.test(
            _test_websocket_hub_startup_skips_fastapi_and_uvicorn,
            "WebSocket Hub 轻量启动不加载 FastAPI 与 uvicorn 并拒绝无效路径",
        )
        await tester.test(
            _test_websocket_transient_disconnect_reconnects_and_recovers,
            "WebSocket 瞬时中断指数退避自动重连并恢复 RPC",
        )
        await tester.test(
            _test_client_check_queue_backoff_and_healthy_reset,
            "客户端队列监控按指数退避重启并在稳定运行后重置退避",
        )
    finally:
        await shared_hub.close()
    return tester
