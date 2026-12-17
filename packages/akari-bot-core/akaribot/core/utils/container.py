import asyncio
import threading
import time
import weakref
from typing import Any, ClassVar


class TokenBucket:
    """令牌桶频率限制机制。"""

    def __init__(self, capacity: int, refill_interval: int):
        self.capacity = capacity
        self.rate = capacity / float(refill_interval) if refill_interval > 0 else capacity
        self.tokens = float(capacity)
        self.ts = time.time()

    def _refill(self):
        now = time.time()
        self.tokens = min(self.capacity, self.tokens + (now - self.ts) * self.rate)
        self.ts = now

    def consume(self, amount: int = 1) -> bool:
        """消耗令牌。"""
        self._refill()
        if self.tokens >= amount:
            self.tokens -= amount
            return True
        return False

    def peek(self) -> float:
        """查看当前令牌数。"""
        now = time.time()
        return min(self.capacity, self.tokens + (now - self.ts) * self.rate)

    def wait_time(self, amount: int = 1) -> float:
        """返回等待下一个令牌的秒数。"""
        self._refill()
        if self.tokens >= amount:
            return 0.0
        return (amount - self.tokens) / self.rate

    def refill(self, amount: int | float = 1):
        """补充令牌。"""
        self._refill()
        self.tokens = min(self.capacity, self.tokens + amount)

    def __repr__(self):
        return f"{self.__class__.__name__}(capacity={self.capacity}, tokens={self.peek():.2f}, rate={self.rate:.2f}/s)"

    def __bool__(self):
        return self.peek() >= 1


class ExpiringTempDict:
    """带有过期时间的字典。"""

    __slots__ = ("exp", "ts", "data", "_lock", "__weakref__")

    # 此处仅保存弱引用，因为记录表仅用于定期清理。
    # 若持有强引用，冷却、绑定码这类不断新建的容器将无法被垃圾回收，导致记录表无限增长。
    _registry: ClassVar[list] = []
    _registry_lock: ClassVar[threading.Lock] = threading.Lock()
    _clear_lock: ClassVar[asyncio.Lock] = asyncio.Lock()

    def __init__(self, exp: int | float = 86400.0, ts: int | float | None = None, data: Any = None, root: bool = True):
        self.exp = exp
        if not ts:
            ts = time.time()
        self.ts = float(ts)
        self.data = data or {}
        self._lock = threading.RLock()
        if root:
            with self._registry_lock:
                self._registry.append(weakref.ref(self))

    def __reversed__(self):
        return reversed(self.data)

    def __iter__(self):
        return iter(self.data)

    def __len__(self) -> int:
        return len(self.data)

    def __getitem__(self, key: str):
        if key not in self.data:
            self.data[key] = ExpiringTempDict(exp=self.exp, root=False)

        v = self.data[key]
        if isinstance(v, ExpiringTempDict):
            if v.is_expired():
                v.clear()
                v.refresh()
            return v

        if self.is_expired():
            return None

        return v

    def __setitem__(self, key: str, value: Any):
        with self._lock:
            self.data[key] = value

    def __delitem__(self, key: str):
        with self._lock:
            del self.data[key]

    def is_expired(self, now: float | None = None) -> bool:
        """判断键是否过期。"""
        now = now or time.time()
        return (now - self.ts) > self.exp

    def refresh(self):
        """刷新键的过期时间。"""
        with self._lock:
            self.ts = time.time()

    def clear_expired(self, now: float | None = None) -> bool:
        """
        清除内部过期数据。
        返回 True 表示自身可被外层删除。
        """
        now = now or time.time()

        with self._lock:
            if not self.is_expired(now):
                to_delete = []
                for k, v in self.data.items():
                    if isinstance(v, ExpiringTempDict):
                        if v.clear_expired(now):
                            to_delete.append(k)

                for k in to_delete:
                    del self.data[k]
                return False

            return len(self.data) == 0

    @classmethod
    async def clear_all(cls, now: float | None = None):
        """清理所有已注册容器中的过期数据。"""
        now = now or time.time()

        async with cls._clear_lock:
            with cls._registry_lock:
                # 同时移除失效的弱引用，避免记录表持续增长。
                alive = [ref for ref in cls._registry if ref() is not None]
                cls._registry[:] = alive
            root_objs = [obj for obj in (ref() for ref in alive) if obj is not None]
            await asyncio.to_thread(cls._sync_clear_all, root_objs, now)

    @staticmethod
    def _sync_clear_all(root_objs, now):
        for obj in root_objs:
            try:
                obj.clear_expired(now)
            except Exception:
                pass

    def to_dict(self) -> dict:
        """转换为标准字典。"""
        with self._lock:
            result = {}
            for k, v in self.data.items():
                if isinstance(v, ExpiringTempDict):
                    result[k] = v.to_dict()
                else:
                    result[k] = v
            result["_ts"] = self.ts
            result["_exp"] = self.exp
            return result

    @classmethod
    def from_dict(cls, d: dict) -> "ExpiringTempDict":
        """从字典构建实例。"""
        obj = cls(ts=d.get("_ts", time.time()), exp=d.get("_exp", 86400))
        for k, v in d.items():
            if k in ("_ts", "_exp"):
                continue
            if isinstance(v, dict):
                obj.data[k] = cls.from_dict(v)
            else:
                obj.data[k] = v
        return obj

    def clear(self):
        """删除所有键。"""
        with self._lock:
            self.data.clear()

    def copy(self):
        """返回浅拷贝。"""
        with self._lock:
            new_obj = ExpiringTempDict(exp=self.exp, ts=self.ts)
            for k, v in self.data.items():
                new_obj.data[k] = v.copy() if isinstance(v, ExpiringTempDict) else v
            return new_obj

    def fromkeys(self, keys, value=None):
        """按给定键创建实例。"""
        with self._lock:
            new_obj = ExpiringTempDict(exp=self.exp)
            for key in keys:
                new_obj.data[key] = value
            return new_obj

    def get(self, key, default=None):
        """按键读取值。"""
        v = self.data.get(key, default)

        if isinstance(v, ExpiringTempDict):
            if v.is_expired():
                v.clear()
                v.refresh()
            return v

        if self.is_expired():
            return default

        return v

    def keys(self):
        """返回键视图。"""
        return self.data.keys()

    def values(self):
        """返回值视图。"""
        return self.data.values()

    def items(self):
        """返回键值对视图。"""
        return self.data.items()

    def pop(self, key, default=None):
        """按键删除并返回值。"""
        with self._lock:
            return self.data.pop(key, default)

    def popitem(self):
        """删除并返回最后一个键值对。"""
        with self._lock:
            return self.data.popitem()

    def setdefault(self, key, default=None):
        """读取键，缺失时写入默认值。"""
        with self._lock:
            return self.data.setdefault(key, default)

    def update(self, other=(), **kwargs):
        """批量写入键值对。"""
        with self._lock:
            if isinstance(other, ExpiringTempDict):
                other = other.data
            elif isinstance(other, dict):
                pass
            else:
                other = dict(other)
            self.data.update(other)
            if kwargs:
                self.data.update(kwargs)

    def __or__(self, other: "dict | ExpiringTempDict"):
        new_obj = self.copy()
        new_obj.update(other)
        return new_obj

    def __ior__(self, other: "dict | ExpiringTempDict"):
        self.update(other)
        return self

    def __ror__(self, other: "dict | ExpiringTempDict"):
        if isinstance(other, dict):
            new_dict = other.copy()
            new_dict.update(self.to_dict())
            return new_dict
        return NotImplemented

    def __repr__(self):
        return f"{self.__class__.__name__}({self.data})"

    def __str__(self):
        return str(self.data)

    def __contains__(self, item):
        if item not in self.data:
            return False

        v = self.data[item]

        if isinstance(v, ExpiringTempDict):
            if v.is_expired():
                v.clear()
                v.refresh()
                return False
            return True

        if self.is_expired():
            return False

        return True

    def __eq__(self, other):
        if isinstance(other, ExpiringTempDict):
            return self.data == other.data
        return self.data == other

    def __ne__(self, other):
        return not self.__eq__(other)

    __hash__ = None

    def __bool__(self):
        return bool(self.data)

    def __getattr__(self, item):
        return getattr(self.data, item)
