"""核心进程运行时容器与跨事件循环同步原语。"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
import sys
from typing import Any, Literal
from weakref import WeakKeyDictionary


class LoopLocalLock:
    """按当前运行事件循环按需绑定 ``asyncio.Lock``，避免跨事件循环复用时抛出异常。"""

    def __init__(self) -> None:
        self._locks: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = WeakKeyDictionary()

    def _get(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        lock = self._locks.get(loop)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[loop] = lock
        return lock

    def locked(self) -> bool:
        """返回当前事件循环对应的锁是否处于占用状态。"""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return False
        lock = self._locks.get(loop)
        return lock.locked() if lock is not None else False

    async def acquire(self) -> Literal[True]:
        """获取当前事件循环对应的互斥锁。"""
        return await self._get().acquire()

    def release(self) -> None:
        """释放当前事件循环对应的互斥锁。"""
        self._get().release()

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.release()


class LoopLocalEvent:
    """按当前运行事件循环按需绑定 ``asyncio.Event``，并同步跨循环触发状态。"""

    def __init__(self) -> None:
        self._events: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Event] = WeakKeyDictionary()
        self._flag = False

    def _get(self) -> asyncio.Event:
        loop = asyncio.get_running_loop()
        event = self._events.get(loop)
        if event is None:
            event = asyncio.Event()
            if self._flag:
                event.set()
            self._events[loop] = event
        return event

    def is_set(self) -> bool:
        """返回事件当前是否处于已触发状态。"""
        return self._flag

    def set(self) -> None:
        """触发事件，并唤醒全部已绑定事件循环上的等待任务。"""
        self._flag = True
        for event in tuple(self._events.values()):
            event.set()

    def clear(self) -> None:
        """清除事件状态，使其恢复为未触发。"""
        self._flag = False
        for event in tuple(self._events.values()):
            event.clear()

    async def wait(self) -> Literal[True]:
        """在当前事件循环中等待事件触发。"""
        return await self._get().wait()


def _reset_core_registries() -> None:
    lock_module = sys.modules.get("akaribot.core.builtins.session.lock")
    if lock_module is not None:
        lock_list = getattr(lock_module, "ExecutionLockList", None)
        if lock_list is not None:
            lock_list._list.clear()
            lock_list._acquired_at.clear()
            lock_list._reservations.clear()
            lock_list._key_waiters.clear()

    union_cache_module = sys.modules.get("akaribot.core.database.union_cache")
    if union_cache_module is not None:
        clear_cache = getattr(union_cache_module, "clear_union_cache", None)
        if callable(clear_cache):
            clear_cache()

    loader_module = sys.modules.get("akaribot.core.loader")
    if loader_module is not None:
        manager = getattr(loader_module, "ModulesManager", None)
        if manager is not None:
            manager._return_cache.clear()


@dataclass
class CoreRuntime:
    """核心进程运行时容器，集中管理全局运行时引用、上下文状态与重置入口。"""

    name: str = "default"
    state: dict[str, Any] = field(default_factory=dict)
    _locks: dict[str, LoopLocalLock] = field(default_factory=dict, repr=False)
    _events: dict[str, LoopLocalEvent] = field(default_factory=dict, repr=False)
    _reset_hooks: list[Callable[[], None]] = field(default_factory=list, repr=False)

    @classmethod
    def default(cls) -> CoreRuntime:
        """返回进程默认运行时容器。"""
        return _default_runtime

    @classmethod
    def current(cls) -> CoreRuntime:
        """返回当前上下文绑定的运行时容器，未明确切换时返回默认容器。"""
        active = _current_runtime.get()
        return active if active is not None else _default_runtime

    def get_lock(self, key: str) -> LoopLocalLock:
        """按名称获取或创建绑定在当前运行时容器中的跨循环互斥锁。"""
        lock = self._locks.get(key)
        if lock is None:
            lock = LoopLocalLock()
            self._locks[key] = lock
        return lock

    def get_event(self, key: str) -> LoopLocalEvent:
        """按名称获取或创建绑定在当前运行时容器中的跨循环事件。"""
        event = self._events.get(key)
        if event is None:
            event = LoopLocalEvent()
            self._events[key] = event
        return event

    def register_reset_hook(self, hook: Callable[[], None]) -> None:
        """注册运行时状态重置回调。"""
        if hook not in self._reset_hooks:
            self._reset_hooks.append(hook)

    def unregister_reset_hook(self, hook: Callable[[], None]) -> None:
        """注销运行时状态重置回调。"""
        if hook in self._reset_hooks:
            self._reset_hooks.remove(hook)

    def reset_all(self) -> None:
        """清理当前容器状态并执行已注册的重置回调，默认容器同时清理核心内存注册表。"""
        self.state.clear()
        self._locks.clear()
        self._events.clear()
        for hook in tuple(self._reset_hooks):
            hook()
        if self is _default_runtime:
            _reset_core_registries()


_default_runtime = CoreRuntime(name="default")
_current_runtime: ContextVar[CoreRuntime | None] = ContextVar("akari_core_runtime", default=None)


@contextmanager
def use_runtime(runtime: CoreRuntime) -> Iterator[CoreRuntime]:
    """在当前上下文作用域内切换运行时容器，退出时自动恢复原有绑定。"""
    token = _current_runtime.set(runtime)
    try:
        yield runtime
    finally:
        _current_runtime.reset(token)


__all__ = ["CoreRuntime", "LoopLocalEvent", "LoopLocalLock", "use_runtime"]
