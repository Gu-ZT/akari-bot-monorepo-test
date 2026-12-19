"""QQBot 适配器状态映射、权限组、缓存、主动推送、导入隔离与退出清理单元测试。"""

import asyncio
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import botpy

import akaribot.adapters.qqbot.context as qqbot_context
from akaribot.adapters.qqbot.config import QQBotConfig
from akaribot.adapters.qqbot.context import (
    QQBotContextManager,
    _MessageSendQueue,
    _PreparedMessage,
    _QueuedMessage,
    _TypingState,
)
from akaribot.adapters.qqbot.info import target_c2c_prefix, target_group_prefix
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.testing import Tester, func_case
from akaribot.testing.timing import TIME_SCALE

# 适配器模块在导入时会注册事件处理函数，此处设为停用状态，避免导入时依据本机配置建立真实连接。
with patch.object(QQBotConfig, "enable", False):
    import akaribot.adapters.qqbot.bot as qqbot_bot_module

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


async def _test_qqbot_group_state_maps_official_bot_state() -> bool:
    session = SessionInfo(
        target_id=f"{target_group_prefix}|group-openid",
        target_from=target_group_prefix,
        client_name="QQBot",
        session_id="bot-state-qqbot-group",
    )
    state_api = SimpleNamespace(
        get_group_bot_state=AsyncMock(
            return_value={
                "member_openid": "bot-openid",
                "joined_at": "2025-06-15T14:30:00+08:00",
                "allow_proactive_msg": False,
                "recv_msg_setting": "only_mention",
                "member_role": "admin",
            }
        )
    )
    with patch.object(qqbot_context, "_get_client", return_value=SimpleNamespace(api=state_api)):
        state = await QQBotContextManager.check_bot_state(session)
    return (
        state.joined is True
        and state.is_admin is True
        and state.can_read_messages is True
        and state.can_read_all_messages is False
        and state.can_send_proactive_messages is False
        and state.permissions["allow_proactive_msg"] is False
        and state.raw["member_openid"] == "bot-openid"
    )


async def _test_non_web_private_context_does_not_claim_management_permissions() -> bool:
    session = SessionInfo(
        target_id=f"{target_c2c_prefix}|user-openid",
        target_from=target_c2c_prefix,
        client_name="QQBot",
        session_id="bot-state-qqbot-private",
    )
    state = await QQBotContextManager.check_bot_state(session)
    return (
        state.joined is True
        and state.can_send_messages is True
        and state.can_send_private_messages is True
        and state.is_owner is None
        and state.is_admin is None
        and state.can_manage_messages is None
        and state.can_manage_members is None
        and state.can_restrict_members is None
    )


async def _test_qqbot_permission_groups():
    api = SimpleNamespace(
        create_guild_role_member=AsyncMock(),
        delete_guild_role_member=AsyncMock(),
    )
    session = SessionInfo(
        target_id="QQBot|Guild|123|456",
        target_from="QQBot|Guild",
        client_name="QQBot",
    )

    with patch("akaribot.adapters.qqbot.context._get_client", return_value=SimpleNamespace(api=api)):
        await QQBotContextManager.grant_permission_group(session, "QQBot|Tiny|1", ["10", "20"])
        await QQBotContextManager.revoke_permission_group(session, "QQBot|Tiny|1", "10")

    return (
        api.create_guild_role_member.await_args_list[0].args == ("123", "10", "1", "456")
        and api.create_guild_role_member.await_args_list[1].args == ("123", "20", "1", "456")
        and api.delete_guild_role_member.await_args.args == ("123", "10", "1", "456")
    )


def _test_qqbot_permission_cache_is_safe_and_bounded() -> bool:
    qqbot_context.permission_cache.clear()
    try:
        qqbot_context.cache_permission("ordinary", False, now=0)
        if qqbot_context.permission_cache:
            return False
        for index in range(qqbot_context.PERMISSION_CACHE_MAX_SIZE + 10):
            qqbot_context.cache_permission(str(index), True, now=float(index))
        newest = str(qqbot_context.PERMISSION_CACHE_MAX_SIZE + 9)
        return (
            len(qqbot_context.permission_cache) == qqbot_context.PERMISSION_CACHE_MAX_SIZE
            and qqbot_context.get_cached_permission(newest, now=float(qqbot_context.PERMISSION_CACHE_MAX_SIZE + 9))
            and not qqbot_context.get_cached_permission(
                newest,
                now=float(qqbot_context.PERMISSION_CACHE_MAX_SIZE + 9 + qqbot_context.PERMISSION_CACHE_TTL + 1),
            )
        )
    finally:
        qqbot_context.permission_cache.clear()


async def _test_qqbot_initiative_worker_stops_and_releases_waiters() -> bool:
    return await _stop_initiative_worker(
        qqbot_context,
        qqbot_context.QQBotFetchedContextManager,
    )


def _test_qqbot_imports_skip_orm_modules() -> bool:
    script = (
        "from unittest.mock import patch\n"
        "from akaribot.adapters.qqbot.config import QQBotConfig\n"
        "with patch.object(QQBotConfig, 'enable', False, create=True):\n"
        "    import akaribot.adapters.qqbot.bot\n"
    )
    return _run_isolated_import_guard(script, _FORBIDDEN_CHAT_ADAPTER_MODULES)


async def _test_qqbot_close_releases_adapter_tasks_and_waiters():
    context_manager = qqbot_bot_module.QQBotContextManager
    session_id = "shutdown-typing"
    queue_key = "group|shutdown-target"
    state = _TypingState()
    send_started = asyncio.Event()
    never_finishes = asyncio.Event()

    async def typing_worker():
        await state.finished.wait()

    async def blocked_send():
        send_started.set()
        await never_finishes.wait()
        return ["unexpected"]

    typing_task = asyncio.create_task(typing_worker())
    queue = _MessageSendQueue()
    loop = asyncio.get_running_loop()
    active_future = loop.create_future()
    pending_future = loop.create_future()
    prepared = _PreparedMessage(
        SimpleNamespace(scope="group", target_id="shutdown-target"),
        blocked_send,
        has_payload=True,
    )
    queue.pending.extend(
        [
            _QueuedMessage(
                active_future,
                prepared,
                1,
                typing_prompt=False,
                typing_state=None,
            ),
            _QueuedMessage(
                pending_future,
                prepared,
                2,
                typing_prompt=False,
                typing_state=None,
            ),
        ]
    )
    context_manager.typing_states[session_id] = state
    context_manager.typing_tasks[session_id] = typing_task
    context_manager.message_send_queues[queue_key] = queue
    queue.worker = asyncio.create_task(context_manager._process_message_send_queue(queue_key, queue))
    await asyncio.wait_for(send_started.wait(), timeout=1 * TIME_SCALE)

    cleanup = AsyncMock()
    stop_worker = AsyncMock()
    sdk_close = AsyncMock()
    try:
        with (
            patch.object(qqbot_bot_module, "client_cleanup", new=cleanup),
            patch.object(qqbot_bot_module.QQBotFetchedContextManager, "stop_task_processor", new=stop_worker),
            patch.object(botpy.Client, "close", new=sdk_close),
        ):
            await qqbot_bot_module.client.close()

        return (
            cleanup.await_count == 1
            and stop_worker.await_count == 1
            and sdk_close.await_count == 1
            and state.finished.is_set()
            and typing_task.done()
            and queue.worker.done()
            and active_future.done()
            and not active_future.cancelled()
            and active_future.result() == []
            and pending_future.done()
            and not pending_future.cancelled()
            and pending_future.result() == []
            and not context_manager.typing_states
            and not context_manager.typing_tasks
            and not context_manager.message_send_queues
        )
    finally:
        state.finished.set()
        never_finishes.set()
        if queue.worker and not queue.worker.done():
            queue.worker.cancel()
        await asyncio.gather(typing_task, queue.worker, return_exceptions=True)
        context_manager.typing_states.pop(session_id, None)
        context_manager.typing_tasks.pop(session_id, None)
        context_manager.message_send_queues.pop(queue_key, None)
        context_manager.prepare_start()


@func_case
async def test_qqbot_platform(tester: Tester):
    """QQBot 适配器状态映射、权限组、缓存、主动推送、导入隔离与退出清理测试。"""
    await tester.test(_test_qqbot_group_state_maps_official_bot_state, "QQBot 映射官方群机器人状态")
    await tester.test(
        _test_non_web_private_context_does_not_claim_management_permissions,
        "非 Web 私聊场景的管理权限字段保持 None",
    )
    await tester.test(_test_qqbot_permission_groups, "QQBot 权限组授予与移除测试")
    await tester.test(_test_qqbot_permission_cache_is_safe_and_bounded, "QQBot 权限缓存仅记录授权结果且有上限")
    await tester.test(
        _test_qqbot_initiative_worker_stops_and_releases_waiters,
        "QQBot 主动推送后台任务关闭并释放等待对象",
    )
    await tester.test(_test_qqbot_imports_skip_orm_modules, "QQBot 适配器导入隔离 ORM 与重型模块")
    await tester.test(
        _test_qqbot_close_releases_adapter_tasks_and_waiters,
        "QQBot 关闭时释放适配器任务与发送等待对象",
    )
    return tester
