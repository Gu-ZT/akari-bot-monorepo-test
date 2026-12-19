"""JobQueue 节点注册、心跳续租、路由解析与 Alive 缓存同步。"""

from __future__ import annotations

import asyncio
import os
import time
from datetime import UTC, datetime
from uuid import uuid4

from akaribot.core.logger import Logger
from akaribot.core.queue.errors import RpcUnavailableError
from akaribot.core.queue.peer import PeerIdentity, PeerRegistry, PeerSelector, ServiceRoute
from akaribot.core.queue.transport import validate_json_value


def _alive_cls():
    from akaribot.core.alive import Alive

    return Alive


class PeerLifecycleMixin:
    """封装 JobQueueBase 的节点身份声明、注册续租与进程内在线缓存同步逻辑。"""

    name: str
    _auto_peer_id: bool
    is_running: bool
    _registered: bool
    _shutting_down: bool
    _maintenance_active: bool
    identity: PeerIdentity | None
    registry: PeerRegistry
    _poller_task: asyncio.Task | None
    _ready_event: asyncio.Event
    HEARTBEAT_INTERVAL_SECONDS: float
    RECONCILE_INTERVAL_SECONDS: float
    SHUTDOWN_OPERATION_TIMEOUT_SECONDS: float
    _next_heartbeat: float
    _next_reconcile: float

    @classmethod
    def configure_peer(
        cls,
        *,
        role: str,
        service: str,
        node_id: str | None = None,
        capabilities: list[str] | tuple[str, ...] = (),
        metadata: dict | None = None,
    ) -> PeerIdentity:
        """声明当前进程节点在共享注册表中的身份与元数据。"""
        if cls.is_running:
            raise RuntimeError("Cannot reconfigure a running JobQueue peer")
        if cls._registered:
            raise RuntimeError("Cannot reconfigure a registered JobQueue peer before stopping it")
        if not isinstance(role, str) or not role or len(role) > 32:
            raise ValueError("Peer role must be a nonempty string no longer than 32 characters")
        if not isinstance(service, str) or not service or len(service) > 128:
            raise ValueError("Peer service must be a nonempty string no longer than 128 characters")
        if not isinstance(capabilities, (list, tuple)) or any(
            not isinstance(capability, str) or not capability for capability in capabilities
        ):
            raise ValueError("Peer capabilities must be a list or tuple of nonempty strings")
        peer_id = "Internal|" + str(uuid4()) if cls._auto_peer_id else cls.name
        if not isinstance(peer_id, str) or not peer_id or len(peer_id) > 128:
            raise ValueError("Peer ID must be a nonempty string no longer than 128 characters")
        if metadata is not None and not isinstance(metadata, dict):
            raise TypeError("Peer metadata must be a dictionary")
        peer_metadata = {**(metadata or {}), "pid": os.getpid()}
        validate_json_value(peer_metadata)
        if node_id is None:
            # 按需导入配置模板，避免仅导入 JobQueue 基础模块时触发配置系统初始化。
            from akaribot.core.config.jobqueue import JobQueueConfig

            node_id = JobQueueConfig.jobqueue_node_id
            if isinstance(node_id, str):
                node_id = node_id.strip() or None
        # 正常启动会在 `pre_init` 中持久化缺失值。该默认值仅供绕过守护进程的独立入口与测试使用。
        resolved_node_id = str(uuid4()) if node_id is None else node_id
        if not isinstance(resolved_node_id, str) or not resolved_node_id or len(resolved_node_id) > 128:
            raise ValueError("Peer node ID must be a nonempty string no longer than 128 characters")
        identity = PeerIdentity(
            peer_id=peer_id,
            node_id=resolved_node_id,
            role=role,
            service=service,
            capabilities=tuple(capabilities),
            metadata=peer_metadata,
        )
        cls.name = peer_id
        cls.identity = identity
        cls._ready_event.clear()
        return identity

    @classmethod
    def validate_target(cls, target: str) -> None:
        """校验目标节点或服务标识是否有效，子类可重写扩展校验逻辑。"""
        if not isinstance(target, str) or not target:
            raise ValueError("RPC destination must be a nonempty string.")

    @classmethod
    async def ensure_target_available(cls, target: str, route: ServiceRoute | None = None) -> None:
        """在任务入队前验证目标节点可用性，子类可按需重写校验逻辑。"""
        return None

    @classmethod
    async def resolve_target(cls, target: str | ServiceRoute) -> str:
        """将服务路由解析为具体就绪实例标识，字符串目标直接返回。"""
        if isinstance(target, ServiceRoute):
            peer = await cls.registry.select_route(target)
            if peer is None:
                raise RpcUnavailableError(f"Service {target.service} has no ready instance.", target=target.service)
            cls._update_peer_cache(peer.snapshot())
            return peer.peer_id
        return target

    @classmethod
    async def wait_ready(cls, timeout: float = 30) -> None:
        if cls.identity is None or cls._ready_event.is_set():
            return
        async with asyncio.timeout(timeout):
            while not cls._ready_event.is_set():
                task = cls._poller_task
                if task is not None and task.done():
                    await task
                    raise RuntimeError("JobQueue poller stopped before peer registration completed")
                await asyncio.sleep(0.01)

    @classmethod
    async def _refresh_peer_cache(cls):
        expired_peer_ids = await cls.registry.expire_stale()
        records = await cls.registry.resolve()
        alive = _alive_cls()

        for peer_id in expired_peer_ids:
            data = alive.values.get(peer_id, {})
            alive.refresh_peer(
                peer_id,
                str(data.get("service", "")),
                role=str(data.get("role", "client")),
                state="stopped",
                capabilities=list(data.get("capabilities", [])),
                metadata={
                    key: value
                    for key, value in data.items()
                    if key
                    not in {
                        "peer_id",
                        "client_name",
                        "service",
                        "role",
                        "state",
                        "capabilities",
                        "lease_until",
                        "ts",
                    }
                },
            )
        alive.replace_peers(records)
        return records

    @staticmethod
    def _update_peer_cache(snapshot: dict, *, force: bool = False) -> None:
        peer_id = snapshot.get("peer_id")
        if not isinstance(peer_id, str) or not peer_id:
            return
        lease_until = snapshot.get("lease_until")
        if isinstance(lease_until, (int, float)):
            lease_until = datetime.fromtimestamp(lease_until, UTC)
        _alive_cls().refresh_peer(
            peer_id,
            str(snapshot.get("service", "")),
            role=str(snapshot.get("role", "client")),
            state=str(snapshot.get("state", "ready")),
            capabilities=list(snapshot.get("capabilities", [])),
            metadata=dict(snapshot.get("metadata", {})),
            lease_until=lease_until,
            force=force,
        )

    @classmethod
    async def _start_peer(cls) -> None:
        if cls.identity is None:
            return
        try:
            await cls.registry.register(cls.identity, "starting")
        except (Exception, asyncio.CancelledError):
            # register() 可能在事务已提交后才因取消或连接异常返回。
            # 此处按唯一 peer_id 尝试注销，避免将未完成注册的实例残留在节点注册表中。
            try:
                await asyncio.shield(cls.registry.unregister(cls.name))
            except Exception:
                Logger.exception(f"Failed to roll back partial JobQueue registration for {cls.name}.")
            raise
        cls._registered = True
        if not await cls.registry.set_state(cls.name, "ready"):
            await cls.registry.register(cls.identity, "ready")
        records = await cls._refresh_peer_cache()
        own = next((record for record in records if record.peer_id == cls.name), None)
        if own is not None:
            await cls.emit_signal(
                "peer.ready",
                own.snapshot(),
                PeerSelector.all().excluding(cls.name),
                timeout=30,
            )
        now = time.monotonic()
        cls._next_heartbeat = now + cls.HEARTBEAT_INTERVAL_SECONDS
        cls._next_reconcile = now + cls.RECONCILE_INTERVAL_SECONDS
        cls._ready_event.set()

    @classmethod
    async def _maintain_peer(cls) -> None:
        if cls.identity is None or cls._shutting_down or cls._maintenance_active:
            return
        now = time.monotonic()
        if now >= cls._next_heartbeat:
            if not await cls.registry.renew(cls.identity):
                await cls.registry.register(cls.identity, "ready")
            cls._next_heartbeat = now + cls.HEARTBEAT_INTERVAL_SECONDS
        if now >= cls._next_reconcile:
            await cls._refresh_peer_cache()
            cls._next_reconcile = now + cls.RECONCILE_INTERVAL_SECONDS

    @classmethod
    async def _stop_peer(cls) -> None:
        if cls.identity is None or not cls._registered:
            return
        unregistered = False
        try:
            await cls.registry.set_state(cls.name, "draining")
            unregistered = await cls.registry.unregister(cls.name)
            if unregistered:
                record = await cls.registry.lookup(cls.name)
                await cls.emit_signal(
                    "peer.stopped",
                    record.snapshot() if record is not None else cls.identity.snapshot("stopped"),
                    PeerSelector.all().excluding(cls.name),
                    timeout=10,
                )
        except Exception:
            Logger.exception(f"Failed to publish peer shutdown for {cls.name}.")
        finally:
            cls._ready_event.clear()
            cls._maintenance_active = False
            _alive_cls().refresh_peer(
                cls.name,
                cls.identity.service,
                role=cls.identity.role,
                state="stopped",
                capabilities=list(cls.identity.capabilities),
                metadata=cls.identity.metadata,
            )
            if not unregistered:
                try:
                    async with asyncio.timeout(cls.SHUTDOWN_OPERATION_TIMEOUT_SECONDS):
                        await cls.registry.unregister(cls.name)
                except TimeoutError:
                    Logger.warning(f"Timed out unregistering JobQueue peer {cls.name}.")
                except Exception:
                    Logger.exception(f"Failed to unregister JobQueue peer {cls.name}.")
            cls._registered = False
