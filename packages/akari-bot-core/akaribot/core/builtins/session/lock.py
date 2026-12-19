"""执行锁模块，用于管理消息执行锁，防止同一用户的多个命令并发执行。"""

import asyncio
import time
import uuid
from typing import TYPE_CHECKING

from akaribot.core.logger import Logger
from akaribot.core.runtime import LoopLocalEvent

if TYPE_CHECKING:
    from akaribot.core.builtins.session.internal import MessageSession

# 单次执行锁的最长持有时间（单位为秒），超过 15 分钟后自动回收。
LOCK_TIMEOUT = 15 * 60


class ExecutionState:
    """仅存在于 Server 进程中的一次命令执行状态。"""

    __slots__ = ("held_contexts", "lock_owner_task", "lock_subject", "lock_token", "typing_owner")

    def __init__(self) -> None:
        self.lock_token: str | None = None
        # parser 的顶层 asyncio.Task 为租约的最终生命周期边界。
        # 未覆盖的退出路径由任务完成回调回收残留租约。
        self.lock_owner_task: asyncio.Task | None = None
        self.held_contexts: list[MessageSession] = []
        # wait_anyone / wait_reply(all_=True) 的结果可能来自其他用户，
        # 执行锁仍需要按照最初发起命令的用户计算。
        self.lock_subject: MessageSession | None = None
        # 输入提示按会话消息 ID 展示，恢复时必须沿用最初发起提示的会话。
        # wait_* 获取的回复会话无法使用自身的 ID 重新启动输入提示。
        self.typing_owner: MessageSession | None = None


class ExecutionLockList:
    """执行锁列表，管理正在执行的消息会话。"""

    # token -> 该租约覆盖的 Union / 物理账号键。保留 `_list` 名称以兼容
    # 运行时调试和旧测试中的 clear()。
    _list: dict[str, frozenset[str]] = {}
    # token -> 获取租约时的单调时钟时间戳，供超时回收判定。
    _acquired_at: dict[str, float] = {}
    # 正在扩展身份域的合并预留范围。单独记录令牌以区分常规命令与同样在扩域的合并命令，
    # 避免 2 个合并命令互相等待。
    _reservations: set[str] = set()
    # 身份键 -> 等待该键释放的事件集合，释放租约时仅唤醒监听键相交的等待者。
    _key_waiters: dict[str, set[LoopLocalEvent]] = {}

    @staticmethod
    def state(msg: "MessageSession") -> ExecutionState:
        """获取仅存在于服务端的会话执行状态，并兼容未调用父类构造器的测试模拟对象。"""
        state = getattr(msg, "_execution_state", None)
        if not isinstance(state, ExecutionState):
            state = ExecutionState()
            msg._execution_state = state
            msg._execution_state_owner = True
        if state.lock_subject is None:
            state.lock_subject = msg
        return state

    @classmethod
    def _subject(cls, msg: "MessageSession") -> "MessageSession":
        return cls.state(msg).lock_subject or msg

    @staticmethod
    def _local_keys(msg: "MessageSession") -> set[str]:
        msg = ExecutionLockList._subject(msg)
        keys = set()
        if msg.session_info.sender_union_id:
            keys.add(msg.session_info.sender_union_id)
        if msg.session_info.sender_id:
            keys.add(msg.session_info.sender_id)
        return keys

    @classmethod
    async def _current_keys(cls, msg: "MessageSession") -> set[str]:
        msg = cls._subject(msg)
        sender_id = msg.session_info.sender_id
        keys = {sender_id} if sender_id else set()
        union_info = getattr(msg.session_info, "sender_union_info", None)
        if union_info is not None and not isinstance(union_info, type) and sender_id:
            # SessionInfo 是入队时快照，等待期间 merge / unbind 可能使其 Union 记录失效，
            # 必须按物理 ID 重新解析，以免遗漏新组成员或错误锁定已分离账号。
            current_union = await type(union_info).get_by_sender_id(sender_id, create=False)
            if current_union is not None:
                keys.add(current_union.union_id)
                keys.update(await current_union.list_bound_ids())
                return keys
        keys.update(cls._local_keys(msg))
        return keys

    @classmethod
    def _owns_active_lease(cls, msg: "MessageSession") -> bool:
        token = cls.state(msg).lock_token
        return isinstance(token, str) and token in cls._list and token == getattr(msg, "_execution_lock_token", None)

    @classmethod
    def _conflicts(cls, keys: set[str]) -> bool:
        return any(keys.intersection(lease_keys) for lease_keys in cls._list.values())

    @classmethod
    def _drop(cls, token: str) -> bool:
        removed_keys = cls._list.pop(token, None)
        cls._acquired_at.pop(token, None)
        cls._reservations.discard(token)
        if removed_keys is not None:
            cls._notify_keys(removed_keys)
            return True
        return False

    @classmethod
    def _sweep(cls) -> None:
        if not cls._acquired_at:
            return
        now = time.monotonic()
        for token, acquired_at in tuple(cls._acquired_at.items()):
            if token not in cls._list:
                cls._acquired_at.pop(token, None)
                continue
            if now - acquired_at < LOCK_TIMEOUT:
                continue
            Logger.warning(
                f"Execution lock for {sorted(cls._list.get(token, ()))} held over {LOCK_TIMEOUT}s, released automatically."
            )
            cls._drop(token)

    @classmethod
    def _next_expiry_delay(cls, keys: frozenset[str] | set[str]) -> float | None:
        if not cls._acquired_at:
            return None
        now = time.monotonic()
        min_remaining: float | None = None
        for token, lease_keys in cls._list.items():
            if not keys.intersection(lease_keys):
                continue
            acquired_at = cls._acquired_at.get(token)
            if acquired_at is None:
                continue
            remaining = max(0.0, LOCK_TIMEOUT - (now - acquired_at))
            if min_remaining is None or remaining < min_remaining:
                min_remaining = remaining
        return min_remaining

    @classmethod
    async def _wait_for_keys(cls, keys: frozenset[str] | set[str]) -> None:
        if not keys:
            return
        event = LoopLocalEvent()
        watched = tuple(keys)
        for key in watched:
            waiters = cls._key_waiters.get(key)
            if waiters is None:
                cls._key_waiters[key] = {event}
            else:
                waiters.add(event)
        try:
            delay = cls._next_expiry_delay(keys)
            if delay is None:
                await event.wait()
                return
            try:
                await asyncio.wait_for(event.wait(), timeout=delay)
            except TimeoutError:
                pass
        finally:
            for key in watched:
                waiters = cls._key_waiters.get(key)
                if waiters is not None:
                    waiters.discard(event)
                    if not waiters:
                        cls._key_waiters.pop(key, None)

    @classmethod
    def _install(cls, msg: "MessageSession", keys: set[str]) -> None:
        state = cls.state(msg)
        token = uuid.uuid4().hex
        state.lock_token = token
        msg._execution_lock_token = token
        cls._list[token] = frozenset(keys)
        cls._acquired_at[token] = time.monotonic()
        cls._bind_owner_task(state)

    @classmethod
    def _bind_owner_task(cls, state: ExecutionState) -> None:
        task = asyncio.current_task()
        if task is None or state.lock_owner_task is task:
            return
        if state.lock_owner_task is not None and not state.lock_owner_task.done():
            # wait_* 的内部辅助 Task 可能共享外层执行状态。租约生命周期仍应由
            # 最初获取该对象的 parser Task 管理，防止被临时辅助 Task 提前回收。
            return
        state.lock_owner_task = task
        task.add_done_callback(
            lambda finished, execution_state=state: cls._release_finished_owner(execution_state, finished)
        )

    @classmethod
    def _release_finished_owner(cls, state: ExecutionState, finished: asyncio.Task) -> None:
        if state.lock_owner_task is not finished:
            return
        state.lock_owner_task = None
        token = state.lock_token
        state.lock_token = None
        if isinstance(token, str):
            cls._drop(token)

    @classmethod
    def _notify_keys(cls, keys: frozenset[str] | set[str]) -> None:
        if not keys or not cls._key_waiters:
            return
        events: set[LoopLocalEvent] = set()
        for key in keys:
            waiters = cls._key_waiters.get(key)
            if waiters:
                events.update(waiters)
        for event in events:
            event.set()

    @classmethod
    async def acquire(cls, msg: "MessageSession", *, wait: bool = False) -> bool:
        """尝试为会话获取执行租约。

        :param msg: 要串行化的会话。
        :param wait: 冲突时是否等待现有租约释放。
        :return: 成功获取时返回 True，已持有租约或非等待模式下存在冲突时返回 False。
        """
        if cls._owns_active_lease(msg):
            return False

        state = cls.state(msg)
        # 服务端重载或测试运行可能清空租约表而残留无效令牌。
        # 共享状态中属于其他会话的活跃令牌必须保留，避免断开对方持有的锁。
        if isinstance(state.lock_token, str) and (
            state.lock_token == getattr(msg, "_execution_lock_token", None) or state.lock_token not in cls._list
        ):
            state.lock_token = None

        while True:
            cls._sweep()
            keys = await cls._current_keys(msg)
            # _current_keys() 的数据库查询会让出执行权，期间同一执行域的其他协程可能已写入令牌。
            # 判定冲突前必须重新确认所有权，否则外层命令会等待自己持有的租约而永久死锁。
            if cls._owns_active_lease(msg):
                return False
            if not keys:
                return False
            if not cls._conflicts(keys):
                # _conflicts() 与 _install() 之间不存在 await 调用，在同一事件循环中具备原子性。
                cls._install(msg, keys)
                return True
            if not wait:
                return False

            await cls._wait_for_keys(keys)

    @classmethod
    async def is_locked(cls, msg: "MessageSession") -> bool:
        """按当前 Union 绑定集检查会话是否与现有租约冲突。"""
        cls._sweep()
        if cls._owns_active_lease(msg):
            return True
        return cls._conflicts(await cls._current_keys(msg))

    @classmethod
    async def reserve(cls, msg: "MessageSession", keys: set[str]) -> bool:
        """扩展当前租约并等待与扩展身份域冲突的其他命令结束。"""
        if not cls._owns_active_lease(msg) and not await cls.acquire(msg, wait=True):
            return False
        state = cls.state(msg)
        token = state.lock_token
        if token is None or token not in cls._list:
            return False
        cls._reservations.intersection_update(cls._list)
        reservation = frozenset(set(cls._list[token]).union(keys))
        # 若 2 个合并命令的扩展域相交，后进入预留范围的命令必须避让。
        # 仅检查“完整覆盖”无法防止 A+B 与 B+C 这类部分重叠，双方会相互等待。
        if any(
            other_token != token
            and other_token in cls._reservations
            and reservation.intersection(cls._list.get(other_token, ()))
            for other_token in tuple(cls._reservations)
        ):
            cls.remove(msg)
            return False
        cls._reservations.add(token)
        cls._list[token] = reservation
        while True:
            cls._sweep()
            if token not in cls._list:
                return False
            if not any(
                other_token != token and reservation.intersection(other) for other_token, other in cls._list.items()
            ):
                return True
            await cls._wait_for_keys(reservation)

    @classmethod
    async def refresh(cls, msg: "MessageSession") -> bool:
        """按数据库中的最新 Union 绑定集刷新当前租约覆盖范围。"""
        if not cls._owns_active_lease(msg):
            return False
        token = cls.state(msg).lock_token
        keys = await cls._current_keys(msg)
        if token is None or not keys or token not in cls._list:
            return False
        old_keys = cls._list[token]
        new_keys = frozenset(keys)
        cls._list[token] = new_keys
        cls._reservations.discard(token)
        cls._notify_keys(old_keys | new_keys)
        return True

    @classmethod
    def add(cls, msg: "MessageSession") -> None:
        """兼容无 I/O 的旧调用点，仅使用会话已有的 Union 和物理 ID。"""
        cls._sweep()
        if cls._owns_active_lease(msg):
            return
        state = cls.state(msg)
        if isinstance(state.lock_token, str) and (
            state.lock_token == getattr(msg, "_execution_lock_token", None) or state.lock_token not in cls._list
        ):
            state.lock_token = None
        keys = cls._local_keys(msg)
        if keys and not cls._conflicts(keys):
            cls._install(msg, keys)

    @classmethod
    def remove(cls, msg: "MessageSession", *, force: bool = False) -> bool:
        """仅释放当前会话自身持有的租约。

        :param msg: 消息会话。
        :param force: 顶层解析流程结束时可清理同一 ExecutionState 上由等待结果会话残留的租约。
            常规调用仅释放该会话实际获取的令牌。
        :return: 成功释放租约时返回 True，否则返回 False。
        """
        state = cls.state(msg)
        token = state.lock_token
        owned_token = getattr(msg, "_execution_lock_token", None)
        if token is None:
            msg._execution_lock_token = None
            return False
        if not force and token != owned_token:
            return False
        if force and state.lock_owner_task is not None and state.lock_owner_task is not asyncio.current_task():
            # 顶层解析流程仅清理仍绑定在自身 Task 上的残留令牌，避免回收已由其他长生命周期 Task 接管的租约。
            return False
        state.lock_token = None
        msg._execution_lock_token = None
        return isinstance(token, str) and cls._drop(token)

    @classmethod
    def release(cls, msg: "MessageSession") -> bool:
        """在等待操作前释放本次执行持有的租约。

        :param msg: 消息会话。
        :return: 成功释放租约时返回 True，否则返回 False。
        """
        if cls.remove(msg):
            return True
        state = cls.state(msg)
        token = state.lock_token
        if not isinstance(token, str) or token not in cls._list:
            return False
        # 同一 ExecutionState 上的租约均属于本次执行，参与者可直接释放。
        state.lock_token = None
        return cls._drop(token)

    @classmethod
    def check(cls, msg: "MessageSession") -> bool:
        """无 I/O 的兼容检查，生产 parser 应使用 :meth:`is_locked`。"""
        cls._sweep()
        if cls._owns_active_lease(msg):
            return True
        return cls._conflicts(cls._local_keys(msg))

    @classmethod
    def get(cls) -> set[str]:
        """返回所有活跃租约覆盖的身份键，用于调试和管理命令。"""
        cls._sweep()
        return {key for lease_keys in cls._list.values() for key in lease_keys}

    @classmethod
    def count(cls, *, exclude: "MessageSession | None" = None) -> int:
        """返回活跃命令租约数量，可排除调用命令自身。"""
        cls._sweep()
        excluded_token = getattr(exclude, "_execution_lock_token", None) if exclude is not None else None
        return sum(token != excluded_token for token in cls._list)


__all__ = ["ExecutionLockList", "ExecutionState"]
