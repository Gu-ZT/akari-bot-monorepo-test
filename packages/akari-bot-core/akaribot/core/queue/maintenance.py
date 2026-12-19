"""JobQueue 停机清理与热重载维护窗口状态机。"""

from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager

from akaribot.core.logger import Logger
from akaribot.core.queue.peer import PeerIdentity, PeerRegistry, PeerSelector


class QueueDrainTimeout(TimeoutError):
    """维护窗口未能在限定时间内处理完运行中的处理函数，调用方应放弃本轮维护。"""

    def __init__(self, peer_name: str, pending: list[asyncio.Task]):
        blocked = ", ".join(task.get_name() for task in pending)
        super().__init__(f"{len(pending)} JobQueue handler(s) did not drain for {peer_name}: {blocked}")
        self.peer_name = peer_name
        self.pending = list(pending)


class MaintenanceMixin:
    """封装 JobQueueBase 的停机清理与可重入维护窗口状态机。"""

    name: str
    identity: PeerIdentity | None
    registry: PeerRegistry
    pause_event: asyncio.Event
    _poll_lock: asyncio.Lock
    _maintenance_lock: asyncio.Lock
    _poller_task: asyncio.Task | None
    _process_tasks: set[asyncio.Task[None]]
    _cleanup_tasks: set[asyncio.Task[None]]
    _registered: bool
    _maintenance_active: bool
    _maintenance_owner: asyncio.Task | None
    _maintenance_exclusive_owner: asyncio.Task | None
    _maintenance_waiters: set[asyncio.Task]
    _shutting_down: bool
    SHUTDOWN_POLL_LOCK_TIMEOUT_SECONDS: float
    SHUTDOWN_OPERATION_TIMEOUT_SECONDS: float
    MAINTENANCE_POLL_LOCK_TIMEOUT_SECONDS: float
    MAINTENANCE_OPERATION_TIMEOUT_SECONDS: float
    MAINTENANCE_DRAIN_POLL_SECONDS: float

    @classmethod
    async def cancel_process_tasks(cls) -> None:
        current = asyncio.current_task()
        tasks = [task for task in cls._process_tasks if task is not current]
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            done, _ = await asyncio.wait(tasks, timeout=cls.SHUTDOWN_OPERATION_TIMEOUT_SECONDS)
            await asyncio.gather(*done, return_exceptions=True)
            cls._process_tasks.difference_update(done)
        cleanup_tasks = [task for task in cls._cleanup_tasks if task is not current]
        for task in cleanup_tasks:
            if not task.done():
                task.cancel()
        if cleanup_tasks:
            done, _ = await asyncio.wait(cleanup_tasks, timeout=cls.SHUTDOWN_OPERATION_TIMEOUT_SECONDS)
            await asyncio.gather(*done, return_exceptions=True)
            cls._cleanup_tasks.difference_update(done)

    @classmethod
    async def wait_process_tasks(cls, timeout: float | None = None) -> list[asyncio.Task]:
        deadline = None if timeout is None else time.monotonic() + max(0.0, timeout)
        while True:
            current = asyncio.current_task()
            # 等待维护锁的任务仅在当前维护窗口释放后才会继续执行，等待其完成会导致死锁。
            # 这类任务在此之前不会执行模块代码，因此不纳入本轮等待范围。
            tasks = [
                task
                for task in cls._process_tasks
                if task is not current and not task.done() and task not in cls._maintenance_waiters
            ]
            if not tasks:
                return []
            if deadline is None:
                wait_timeout = cls.MAINTENANCE_DRAIN_POLL_SECONDS
            else:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return tasks
                wait_timeout = min(remaining, cls.MAINTENANCE_DRAIN_POLL_SECONDS)
            # 分片等待，因为运行中的处理函数随时可能转为等待维护锁，需要重新筛选。
            await asyncio.wait(tasks, timeout=wait_timeout)

    @classmethod
    async def stop_job_queue(cls) -> None:
        task = cls._poller_task
        if task is None or task is asyncio.current_task():
            if cls._registered:
                try:
                    async with asyncio.timeout(cls.SHUTDOWN_OPERATION_TIMEOUT_SECONDS):
                        await cls._stop_peer()
                except TimeoutError:
                    Logger.warning(f"Timed out stopping JobQueue peer {cls.name}.")
            return
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        if cls._registered:
            try:
                async with asyncio.timeout(cls.SHUTDOWN_OPERATION_TIMEOUT_SECONDS):
                    await cls._stop_peer()
            except TimeoutError:
                Logger.warning(f"Timed out stopping JobQueue peer {cls.name}.")

    @classmethod
    async def _acquire_shutdown_poll_lock(cls) -> bool:
        try:
            async with asyncio.timeout(cls.SHUTDOWN_POLL_LOCK_TIMEOUT_SECONDS):
                await cls._poll_lock.acquire()
        except TimeoutError:
            Logger.warning(f"Timed out waiting for JobQueue poll lock while shutting down {cls.name}.")
            return False
        return True

    @classmethod
    async def begin_shutdown(cls) -> None:
        already_shutting_down = cls._shutting_down
        cls._shutting_down = True
        cls.pause_event.clear()
        poll_lock_acquired = True
        if not already_shutting_down and cls._registered:
            poll_lock_acquired = await cls._acquire_shutdown_poll_lock()
            if poll_lock_acquired:
                cls._poll_lock.release()
        if already_shutting_down or cls.identity is None or not cls._registered or not poll_lock_acquired:
            return
        try:
            async with asyncio.timeout(cls.SHUTDOWN_OPERATION_TIMEOUT_SECONDS):
                await cls.registry.set_state(cls.name, "draining")
                cls._update_peer_cache(cls.identity.snapshot("draining"))
                await cls.emit_signal(
                    "peer.draining",
                    cls.identity.snapshot("draining"),
                    PeerSelector.all().excluding(cls.name),
                    timeout=10,
                )
        except TimeoutError:
            Logger.warning(f"Timed out publishing JobQueue peer shutdown for {cls.name}.")
        except Exception:
            Logger.exception(f"Failed to publish peer draining state for {cls.name}.")

    @classmethod
    @asynccontextmanager
    async def maintenance_window(cls, *, exclusive: bool = True):
        """等待正在执行的处理函数完成，并按需在维护期间暂停队列轮询。"""
        current = asyncio.current_task()
        if current is None:
            raise RuntimeError("maintenance_window must be used within a running event loop")
        if cls._maintenance_owner is current:
            if exclusive and cls._maintenance_exclusive_owner is not current:
                poll_lock_acquired = await cls._acquire_poll_lock(
                    cls.MAINTENANCE_POLL_LOCK_TIMEOUT_SECONDS,
                    "maintenance",
                )
                if not poll_lock_acquired:
                    raise TimeoutError("Timed out waiting for JobQueue poll lock during maintenance.")
                try:
                    cls._maintenance_exclusive_owner = current
                    try:
                        yield
                    finally:
                        cls._maintenance_exclusive_owner = None
                finally:
                    if poll_lock_acquired:
                        cls._poll_lock.release()
            else:
                # asyncio.Lock 不可重入。嵌套窗口复用同一任务已有的范围。
                yield
            return
        cls._maintenance_waiters.add(current)
        try:
            async with cls._maintenance_lock:
                cls._maintenance_waiters.discard(current)
                cls.pause_event.clear()
                maintenance_started = False
                try:
                    poll_lock_acquired = await cls._acquire_poll_lock(
                        cls.MAINTENANCE_POLL_LOCK_TIMEOUT_SECONDS,
                        "maintenance",
                    )
                    if not poll_lock_acquired:
                        raise TimeoutError("Timed out waiting for JobQueue poll lock during maintenance.")
                    cls._poll_lock.release()
                    deadline = time.monotonic() + cls.MAINTENANCE_OPERATION_TIMEOUT_SECONDS
                    async with asyncio.timeout_at(deadline):
                        maintenance_started = await cls._begin_maintenance()
                    pending = await cls.wait_process_tasks(deadline - time.monotonic())
                    if pending:
                        error = QueueDrainTimeout(cls.name, pending)
                        Logger.warning(str(error))
                        raise error
                    cls._maintenance_owner = current
                    try:
                        if exclusive:
                            poll_lock_acquired = await cls._acquire_poll_lock(
                                cls.MAINTENANCE_POLL_LOCK_TIMEOUT_SECONDS,
                                "maintenance",
                            )
                            if not poll_lock_acquired:
                                raise TimeoutError("Timed out waiting for JobQueue poll lock during maintenance.")
                            try:
                                cls._maintenance_exclusive_owner = current
                                try:
                                    yield
                                finally:
                                    cls._maintenance_exclusive_owner = None
                            finally:
                                if poll_lock_acquired:
                                    cls._poll_lock.release()
                        else:
                            yield
                    finally:
                        cls._maintenance_owner = None
                finally:
                    if maintenance_started or cls._maintenance_active:
                        try:
                            async with asyncio.timeout(cls.MAINTENANCE_OPERATION_TIMEOUT_SECONDS):
                                await cls._end_maintenance()
                        except TimeoutError:
                            Logger.warning(f"Timed out ending JobQueue maintenance for {cls.name}.")
                    if not cls._shutting_down:
                        cls.pause_event.set()
        finally:
            cls._maintenance_waiters.discard(current)

    @classmethod
    async def _acquire_poll_lock(cls, timeout: float, operation: str) -> bool:
        try:
            async with asyncio.timeout(timeout):
                await cls._poll_lock.acquire()
        except TimeoutError:
            Logger.warning(f"Timed out waiting for JobQueue poll lock during {operation} for {cls.name}.")
            return False
        return True

    @classmethod
    async def _begin_maintenance(cls) -> bool:
        if cls.identity is None or not cls._registered or cls._shutting_down or cls._maintenance_active:
            return False
        try:
            if not await cls.registry.set_state(
                cls.name,
                "maintenance",
                lease_seconds=cls.registry.MAINTENANCE_LEASE_SECONDS,
            ):
                return False
        except Exception:
            Logger.exception(f"Failed to enter peer maintenance state for {cls.name}.")
            return False
        cls._maintenance_active = True
        cls._update_peer_cache(cls.identity.snapshot("maintenance"))
        try:
            await cls.emit_signal(
                "peer.maintenance",
                cls.identity.snapshot("maintenance"),
                PeerSelector.all().excluding(cls.name),
                timeout=10,
            )
        except Exception:
            Logger.exception(f"Failed to publish peer maintenance state for {cls.name}.")
        return True

    @classmethod
    async def _end_maintenance(cls) -> None:
        try:
            if cls.identity is None or not cls._registered or cls._shutting_down:
                return
            await cls.registry.register(cls.identity, "ready")
            records = await cls.registry.resolve(PeerSelector.peer(cls.name))
            if not records:
                return
            snapshot = records[0].snapshot()
            cls._update_peer_cache(snapshot, force=True)
            await cls.emit_signal(
                "peer.resumed",
                snapshot,
                PeerSelector.all().excluding(cls.name),
                timeout=10,
            )
        except Exception:
            Logger.exception(f"Failed to publish peer resumed state for {cls.name}.")
        finally:
            cls._maintenance_active = False

    @classmethod
    @asynccontextmanager
    async def shutdown_window(cls):
        """停止新任务认领、取消处理函数，并在退出前暂停队列轮询。"""
        await cls.begin_shutdown()
        poll_lock_acquired = False
        try:
            await cls.cancel_process_tasks()
            poll_lock_acquired = await cls._acquire_shutdown_poll_lock()
            yield
        finally:
            if poll_lock_acquired:
                cls._poll_lock.release()
            cls._shutting_down = False
            cls.pause_event.set()
