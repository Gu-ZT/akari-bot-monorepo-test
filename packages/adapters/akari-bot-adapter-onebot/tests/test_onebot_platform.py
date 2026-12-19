"""OneBot 适配器状态映射、权限组、管理、缓存、主动推送队列、导入隔离与退出清理单元测试。"""

import asyncio
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import akaribot.adapters.onebot.context as onebot_context
from akaribot.adapters.onebot.config import AiocqhttpConfig
from akaribot.adapters.onebot.context import OneBotContextManager
from akaribot.adapters.onebot.info import target_group_prefix
from akaribot.core.builtins.message.chain import MessageChain
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.testing import Tester, func_case
from akaribot.testing.timing import TIME_SCALE

# 适配器模块在导入时会注册事件处理函数，此处设为停用状态，避免导入时依据本机配置建立真实连接。
with patch.object(AiocqhttpConfig, "enable", False):
    import akaribot.adapters.onebot.bot as onebot_bot_module

_FORBIDDEN_CHAT_ADAPTER_MODULES = (
    "akaribot.core.utils.web_render",
    "akaribot.core.queue.server",
    "playwright",
    "tortoise",
    "asyncmy",
)


def _fake_post_session(target_id: str = "Test|Group|1", high_priority: bool = False) -> SimpleNamespace:
    return SimpleNamespace(
        target_id=target_id,
        target_union_info=SimpleNamespace(target_data={"in_post_whitelist": high_priority}),
    )


def _run_isolated_import_guard(script: str, forbidden: tuple[str, ...]) -> bool:
    check_script = (
        "import sys\n"
        f"{script}\n"
        f"forbidden = {forbidden!r}\n"
        "loaded = [\n"
        "    prefix for prefix in forbidden\n"
        "    if any(name == prefix or name.startswith(prefix + '.') for name in sys.modules)\n"
        "]\n"
        "assert not loaded, f'unexpected modules loaded: {loaded}'\n"
    )
    probe = subprocess.run(
        [sys.executable, "-c", check_script],
        capture_output=True,
        timeout=30,
        check=False,
    )
    return probe.returncode == 0


async def _test_onebot_group_state_maps_bot_role() -> bool:
    session = SessionInfo(
        target_id=f"{target_group_prefix}|123",
        target_from=target_group_prefix,
        client_name="QQ",
        bot_id="456",
        session_id="bot-state-onebot-group",
    )
    call_action = AsyncMock(return_value={"user_id": 456, "role": "admin", "nickname": "Akari"})
    with patch.object(onebot_context.aiocqhttp_bot, "call_action", new=call_action):
        state = await OneBotContextManager.check_bot_state(session)
    return (
        state.joined is True
        and state.is_admin is True
        and state.is_owner is False
        and state.can_restrict_members is True
        and state.permissions["role"] == "admin"
        and {"group_id": 123, "user_id": 456}.items() <= call_action.await_args.kwargs.items()
    )


async def _test_onebot_permission_groups():
    call_action = AsyncMock(return_value=None)
    session = SessionInfo(
        target_id="QQ|Group|123",
        target_from="QQ|Group",
        sender_id="QQ|1",
        sender_from="QQ",
        client_name="QQ",
        session_id="onebot-permission-groups",
    )

    with patch.object(onebot_context.aiocqhttp_bot, "call_action", new=call_action):
        await OneBotContextManager.grant_permission_group(session, ["QQ|1", "QQ|2"], ["admin"])
        await OneBotContextManager.revoke_permission_group(session, "QQ|1", "admin")
        # OneBot 原生权限组仅包含“管理员”，传入其余权限组时适配器会跳过处理，避免发起无效调用。
        await OneBotContextManager.grant_permission_group(session, "QQ|1", "role|10")

    calls = call_action.await_args_list
    api_calls = [item.args for item in calls]
    api_kwargs = [item.kwargs for item in calls]
    return api_calls == [("set_group_admin",)] * 3 and api_kwargs == [
        {"group_id": 123, "user_id": 1, "enable": True},
        {"group_id": 123, "user_id": 2, "enable": True},
        {"group_id": 123, "user_id": 1, "enable": False},
    ]


async def _test_onebot_native_permission_queries_requested_member():
    session = SessionInfo(
        target_id="QQ|Group|123",
        target_from="QQ|Group",
        sender_id="QQ|111",
        sender_from="QQ",
        client_name="QQ",
        session_id="onebot-native-permission",
    )
    call_action = AsyncMock(return_value={"role": "admin"})
    with patch.object(onebot_context.aiocqhttp_bot, "call_action", new=call_action):
        target_is_admin = await OneBotContextManager.check_native_permission(session, "QQ|222")
        call_action.reset_mock()
        call_action.return_value = {"role": "member"}
        target_is_member = await OneBotContextManager.check_native_permission(session, "QQ|222")
    return (
        target_is_admin is True
        and target_is_member is False
        and {"group_id": 123, "user_id": 222}.items() <= call_action.await_args.kwargs.items()
    )


async def _test_onebot_private_list_failure_returns_empty():
    session = SessionInfo(
        target_id="QQ|Group|123",
        target_from="QQ|Group",
        sender_id="QQ|123",
        sender_from="QQ",
        client_name="QQ",
        session_id="onebot-private-list-failure",
    )
    send = AsyncMock()
    with (
        patch.object(
            onebot_context,
            "get_available_private_list",
            new=AsyncMock(side_effect=RuntimeError("friend list failed")),
        ),
        patch.object(OneBotContextManager, "send_message", new=send),
    ):
        try:
            result = await OneBotContextManager.send_private_msg(
                session,
                "QQ|456",
                MessageChain.assign("hello"),
            )
        except Exception:
            return False
    return result == [] and send.await_count == 0


def _test_onebot_typing_cache_is_bounded_and_expires() -> bool:
    onebot_context.last_send_typing_time.clear()
    try:
        for index in range(onebot_context.TYPING_CACHE_MAX_SIZE + 10):
            onebot_context._record_typing_prompt(str(index), now=float(index))
        bounded = len(onebot_context.last_send_typing_time) == onebot_context.TYPING_CACHE_MAX_SIZE
        expired = not onebot_context._typing_prompt_on_cooldown(
            str(onebot_context.TYPING_CACHE_MAX_SIZE + 9),
            now=float(onebot_context.TYPING_CACHE_MAX_SIZE + 9 + onebot_context.TYPING_CACHE_TTL + 1),
        )
        return bounded and expired and not onebot_context.last_send_typing_time
    finally:
        onebot_context.last_send_typing_time.clear()


async def _test_onebot_typing_end_cannot_miss_registration() -> bool:
    session = SimpleNamespace(session_id="onebot-typing-race", target_from="private")
    OneBotContextManager.context[session.session_id] = object()
    try:
        await OneBotContextManager.start_typing(session)
        await OneBotContextManager.end_typing(session)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        return (
            session.session_id not in OneBotContextManager.typing_flags
            and session.session_id not in OneBotContextManager.typing_tasks
        )
    finally:
        OneBotContextManager.context.pop(session.session_id, None)
        OneBotContextManager.typing_flags.pop(session.session_id, None)
        task = OneBotContextManager.typing_tasks.pop(session.session_id, None)
        if task:
            task.cancel()


def _test_initiative_queue_fairness() -> bool:
    onebot_context._tasks_high_priority.clear()
    onebot_context._tasks.clear()
    onebot_context.OneBotFetchedContextManager._high_priority_count = 0
    try:
        onebot_context._tasks_high_priority.extend((f"high-{index}",) for index in range(6))
        onebot_context._tasks.append(("normal",))
        selected = [onebot_context.OneBotFetchedContextManager._take_next_task() for _ in range(6)]
        return [high_priority for _, high_priority in selected] == [True, True, True, True, True, False]
    finally:
        onebot_context._tasks_high_priority.clear()
        onebot_context._tasks.clear()
        onebot_context.OneBotFetchedContextManager._high_priority_count = 0


async def _test_initiative_queue_capacity_and_cancel_cleanup() -> bool:
    onebot_context._tasks_high_priority.clear()
    onebot_context._tasks.clear()
    try:
        onebot_context._tasks.extend((None,) for _ in range(onebot_context.INITIATIVE_QUEUE_MAX_SIZE))
        overflow = await onebot_context.OneBotFetchedContextManager.send_message(_fake_post_session(), None)
        if overflow != [] or len(onebot_context._tasks) != onebot_context.INITIATIVE_QUEUE_MAX_SIZE:
            return False

        onebot_context._tasks.clear()
        waiting = asyncio.create_task(
            onebot_context.OneBotFetchedContextManager.send_message(_fake_post_session(), None)
        )
        await asyncio.sleep(0)
        waiting.cancel()
        await asyncio.gather(waiting, return_exceptions=True)
        return not onebot_context._tasks and not onebot_context._tasks_high_priority
    finally:
        onebot_context._tasks_high_priority.clear()
        onebot_context._tasks.clear()


async def _test_high_priority_queue_keeps_reserved_capacity() -> bool:
    onebot_context._tasks_high_priority.clear()
    onebot_context._tasks.clear()
    loop = asyncio.get_running_loop()
    queued_futures = []
    try:
        for _ in range(onebot_context.INITIATIVE_QUEUE_MAX_SIZE):
            future = loop.create_future()
            queued_futures.append(future)
            onebot_context._tasks.append((future, _fake_post_session(), None, True, True, True))

        high_priority = asyncio.create_task(
            onebot_context.OneBotFetchedContextManager.send_message(
                _fake_post_session(high_priority=True),
                None,
            )
        )
        await asyncio.sleep(0)
        admitted = len(onebot_context._tasks_high_priority) == 1 and queued_futures[0].result() == []
        high_priority.cancel()
        await asyncio.gather(high_priority, return_exceptions=True)
        return admitted and len(onebot_context._tasks) == onebot_context.INITIATIVE_QUEUE_MAX_SIZE - 1
    finally:
        for future in queued_futures:
            if not future.done():
                future.cancel()
        onebot_context._tasks_high_priority.clear()
        onebot_context._tasks.clear()


async def _stop_initiative_worker(context_module, manager) -> bool:
    if not hasattr(manager, "stop_task_processor"):
        return False

    context_module._tasks_high_priority.clear()
    context_module._tasks.clear()
    release = asyncio.Event()

    async def idle_worker():
        await release.wait()

    worker = asyncio.create_task(idle_worker())
    manager._processor_task = worker
    waiting = asyncio.create_task(manager.send_message(_fake_post_session(), None))
    await asyncio.sleep(0)
    try:
        await manager.stop_task_processor()
        result = await asyncio.wait_for(waiting, timeout=1)
        return (
            result == []
            and worker.cancelled()
            and manager._processor_task is None
            and not context_module._tasks
            and not context_module._tasks_high_priority
        )
    finally:
        release.set()
        if not worker.done():
            worker.cancel()
        if not waiting.done():
            waiting.cancel()
        await asyncio.gather(worker, waiting, return_exceptions=True)
        manager._processor_task = None
        context_module._tasks_high_priority.clear()
        context_module._tasks.clear()


async def _test_initiative_workers_stop_and_release_waiters() -> bool:
    return await _stop_initiative_worker(
        onebot_context,
        onebot_context.OneBotFetchedContextManager,
    )


def _test_onebot_imports_skip_orm_modules() -> bool:
    script = (
        "from unittest.mock import patch\n"
        "from akaribot.adapters.onebot.config import AiocqhttpConfig\n"
        "with patch.object(AiocqhttpConfig, 'enable', False, create=True):\n"
        "    import akaribot.adapters.onebot.bot\n"
    )
    return _run_isolated_import_guard(script, _FORBIDDEN_CHAT_ADAPTER_MODULES)


async def _test_onebot_shutdown_releases_typing_tasks_and_cache():
    context_manager = OneBotContextManager
    session_id = "onebot-shutdown-typing"
    cache_key = "QQ|shutdown-user"
    action_started = asyncio.Event()

    async def call_action(*args, **kwargs):
        action_started.set()
        return {}

    session_info = SimpleNamespace(
        session_id=session_id,
        target_from=onebot_context.target_group_prefix,
        sender_id=cache_key,
        message_id="shutdown-message",
    )
    context_manager.context[session_id] = object()
    previous_impl = onebot_context.Temp.data.get("onebot_impl")
    onebot_context.Temp.data["onebot_impl"] = "llonebot"
    onebot_context.last_send_typing_time[cache_key] = 1.0

    stop_worker = AsyncMock()
    cleanup = AsyncMock()
    try:
        with patch.object(onebot_context.aiocqhttp_bot, "call_action", new=call_action):
            await context_manager.start_typing(session_info)
            await asyncio.wait_for(action_started.wait(), timeout=1 * TIME_SCALE)

        typing_flag = context_manager.typing_flags.get(session_id)
        typing_task = context_manager.typing_tasks.get(session_id)
        if typing_flag is None or typing_task is None:
            return False

        with (
            patch.object(onebot_bot_module.OneBotFetchedContextManager, "stop_task_processor", new=stop_worker),
            patch.object(onebot_bot_module, "client_cleanup", new=cleanup),
        ):
            await onebot_bot_module.shutdown()

        return (
            stop_worker.await_count == 1
            and cleanup.await_count == 1
            and typing_flag.is_set()
            and typing_task.done()
            and not context_manager.typing_flags
            and not context_manager.typing_tasks
            and not onebot_context.last_send_typing_time
        )
    finally:
        flag = context_manager.typing_flags.pop(session_id, None)
        if flag:
            flag.set()
        task = context_manager.typing_tasks.pop(session_id, None)
        if task and not task.done():
            task.cancel()
        if task:
            await asyncio.gather(task, return_exceptions=True)
        context_manager.context.pop(session_id, None)
        onebot_context.last_send_typing_time.clear()
        if previous_impl is None:
            onebot_context.Temp.data.pop("onebot_impl", None)
        else:
            onebot_context.Temp.data["onebot_impl"] = previous_impl


@func_case
async def test_onebot_platform(tester: Tester):
    """OneBot 适配器状态映射、权限组、管理、缓存、队列、导入隔离与退出清理测试。"""
    await tester.test(_test_onebot_group_state_maps_bot_role, "OneBot 映射机器人群聊角色")
    await tester.test(_test_onebot_permission_groups, "OneBot 权限组授予与移除测试")
    await tester.test(
        _test_onebot_native_permission_queries_requested_member,
        "OneBot 原生权限查询指定成员",
    )
    await tester.test(_test_onebot_private_list_failure_returns_empty, "OneBot 好友列表查询失败返回空消息 ID")
    await tester.test(_test_onebot_typing_cache_is_bounded_and_expires, "OneBot 输入状态缓存有界并按期过期")
    await tester.test(_test_onebot_typing_end_cannot_miss_registration, "OneBot 输入状态启动与停止并发竞争")
    await tester.test(_test_initiative_queue_fairness, "主动推送队列公平调度")
    await tester.test(_test_initiative_queue_capacity_and_cancel_cleanup, "主动推送队列容量与取消清理")
    await tester.test(_test_high_priority_queue_keeps_reserved_capacity, "主动推送高优先级保留容量")
    await tester.test(_test_initiative_workers_stop_and_release_waiters, "OneBot 主动推送后台任务关闭并释放等待对象")
    await tester.test(_test_onebot_imports_skip_orm_modules, "OneBot 适配器导入隔离 ORM 与重型模块")
    await tester.test(
        _test_onebot_shutdown_releases_typing_tasks_and_cache,
        "OneBot 退出时释放输入状态任务与缓存",
    )
    return tester
