"""Matrix 适配器状态映射、成员事件与退出清理单元测试。"""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import nio

import akaribot.adapters.matrix.context as matrix_context
from akaribot.adapters.matrix import events as matrix_events
from akaribot.adapters.matrix.config import MatrixConfig
from akaribot.adapters.matrix.info import target_prefix
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.core.queue.contracts import ServerAPI
from akaribot.testing import Tester, func_case

# 适配器模块在导入时会注册事件处理函数，此处设为停用状态，避免导入时依据本机配置建立真实连接。
with patch.object(MatrixConfig, "enable", False):
    import akaribot.adapters.matrix.bot as matrix_bot_module


async def _capture_event(module, callback, *args, **kwargs):
    event_info = SimpleNamespace()
    assign = AsyncMock(return_value=event_info)
    process = AsyncMock(return_value="task-id")
    with patch.object(module.EventInfo, "assign", new=assign), patch.object(module.Bot, "process_event", new=process):
        result = await callback(*args, **kwargs)

    process.assert_awaited_once_with(event_info)
    return result, assign.await_args.kwargs


def _event_matches(actual, expected) -> bool:
    # 仅校验预期字典中声明的字段，避免平台新增事件字段触发误报。
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and _event_matches(actual[key], value) for key, value in expected.items()
        )
    return actual == expected


async def _test_matrix_power_levels_map_to_common_permissions() -> bool:
    session = SessionInfo(
        target_id=f"{target_prefix}|!room:test",
        target_from=target_prefix,
        client_name="Matrix",
        session_id="bot-state-matrix",
    )
    member = nio.RoomGetStateEventResponse({"membership": "join"}, "m.room.member", "@bot:test", "!room:test")
    power_levels = nio.RoomGetStateEventResponse(
        {
            "users": {"@bot:test": 60},
            "events": {"m.room.message": 10, "m.reaction": 20},
            "redact": 50,
            "ban": 50,
            "kick": 50,
            "invite": 0,
        },
        "m.room.power_levels",
        "",
        "!room:test",
    )
    client = SimpleNamespace(user_id="@bot:test", room_get_state_event=AsyncMock(side_effect=[member, power_levels]))
    with patch.object(matrix_context, "matrix_bot", client):
        state = await matrix_context.MatrixContextManager.check_bot_state(session)
    return (
        state.joined is True
        and state.is_admin is True
        and state.can_send_messages is True
        and state.can_manage_messages is True
        and state.can_restrict_members is True
        and state.permissions["power_level"] == 60
    )


async def _test_matrix_room_member_joined():
    sender_id = "Matrix|alice:example.org"
    predicate_args = {
        "member_id": "@alice:example.org",
        "bot_id": "@bot:example.org",
        "membership": "join",
        "prev_membership": "invite",
        "sender_id": sender_id,
        "ignored_sender": [],
    }
    if matrix_events.should_dispatch_member_joined(initial_sync_complete=False, **predicate_args):
        return False
    if not matrix_events.should_dispatch_member_joined(initial_sync_complete=True, **predicate_args):
        return False
    if matrix_events.should_dispatch_member_joined(
        initial_sync_complete=True,
        **(predicate_args | {"prev_membership": "join"}),
    ):
        return False

    result, event = await _capture_event(
        matrix_events,
        matrix_events.member_joined,
        "@alice:example.org",
        "!room:example.org",
        "event-3",
    )
    json.dumps(event["data"])
    return result == "task-id" and _event_matches(
        event,
        {
            "event_name": "member_joined",
            "target_id": "Matrix|Room|!room:example.org",
            "target_from": "Matrix|Room",
            "client_name": "Matrix",
            "sender_id": sender_id,
            "sender_from": "Matrix",
            "data": {"event_id": "event-3"},
        },
    )


async def _test_matrix_room_member_left():
    sender_id = "Matrix|alice:example.org"
    predicate_args = {
        "member_id": "@alice:example.org",
        "bot_id": "@bot:example.org",
        "prev_membership": "join",
        "sender_id": sender_id,
        "ignored_sender": [],
    }
    if matrix_events.should_dispatch_member_left(
        initial_sync_complete=False,
        membership="leave",
        **predicate_args,
    ):
        return False
    if not matrix_events.should_dispatch_member_left(
        initial_sync_complete=True,
        membership="leave",
        **predicate_args,
    ):
        return False
    if not matrix_events.should_dispatch_member_left(
        initial_sync_complete=True,
        membership="ban",
        **predicate_args,
    ):
        return False
    if matrix_events.should_dispatch_member_left(
        initial_sync_complete=True,
        membership="leave",
        **(predicate_args | {"prev_membership": "invite"}),
    ):
        return False

    result, event = await _capture_event(
        matrix_events,
        matrix_events.member_left,
        "@alice:example.org",
        "!room:example.org",
        "event-5",
    )
    json.dumps(event["data"])
    return result == "task-id" and _event_matches(
        event,
        {
            "event_name": "member_left",
            "target_id": "Matrix|Room|!room:example.org",
            "target_from": "Matrix|Room",
            "client_name": "Matrix",
            "sender_id": sender_id,
            "sender_from": "Matrix",
            "data": {"event_id": "event-5"},
        },
    )


async def _test_matrix_sync_failure_cleans_up_client():
    if not hasattr(matrix_bot_module, "client_cleanup"):
        return False

    matrix_bot = matrix_bot_module.matrix_bot
    client_cleanup = AsyncMock()
    set_presence = AsyncMock()
    close = AsyncMock()

    with (
        patch.object(matrix_bot_module.client, "store_path_next_batch", new=Path("__missing_next_batch__")),
        patch.object(matrix_bot_module.client, "device_name", new=""),
        patch.object(matrix_bot_module.client, "megolm_backup_passphrase", new=""),
        patch.object(matrix_bot_module, "client_init", new=AsyncMock()),
        patch.object(matrix_bot_module, "client_cleanup", new=client_cleanup),
        patch.object(ServerAPI, "get_bot_version", new=AsyncMock(return_value="test")),
        patch.object(matrix_bot, "olm", new=None),
        patch.object(matrix_bot, "add_response_callback", new=MagicMock()),
        patch.object(matrix_bot, "add_event_callback", new=MagicMock()),
        patch.object(matrix_bot, "add_to_device_callback", new=MagicMock()),
        patch.object(matrix_bot, "sync", new=AsyncMock(return_value=SimpleNamespace())),
        patch.object(matrix_bot, "_handle_invited_rooms", new=AsyncMock()),
        patch.object(matrix_bot, "_handle_joined_rooms", new=AsyncMock()),
        patch.object(matrix_bot, "set_presence", new=set_presence),
        patch.object(matrix_bot, "sync_forever", new=AsyncMock(side_effect=RuntimeError("sync failed"))),
        patch.object(matrix_bot, "close", new=close),
    ):
        matrix_bot_module.initial_sync_complete = False
        try:
            await matrix_bot_module.start()
        except RuntimeError as exc:
            raised = str(exc) == "sync failed"
        else:
            raised = False

    return (
        raised
        and set_presence.await_args_list[-1].args == ("offline",)
        and client_cleanup.await_count == 1
        and close.await_count == 1
    )


async def _test_matrix_runner_closes_event_loop():
    if not hasattr(matrix_bot_module, "run"):
        return False

    class FakeLoop:
        def __init__(self):
            self.awaited = 0
            self.closed = False

        def run_until_complete(self, awaitable):
            self.awaited += 1
            awaitable.close()

        async def shutdown_asyncgens(self):
            pass

        async def shutdown_default_executor(self):
            pass

        def close(self):
            self.closed = True

    loop = FakeLoop()
    set_event_loop = MagicMock()
    with (
        patch.object(matrix_bot_module.asyncio, "new_event_loop", return_value=loop),
        patch.object(matrix_bot_module.asyncio, "set_event_loop", new=set_event_loop),
        patch.object(matrix_bot_module.asyncio, "all_tasks", return_value=set()),
        patch.object(matrix_bot_module, "start", new=AsyncMock()),
    ):
        matrix_bot_module.run()

    set_loop_calls = [item.args for item in set_event_loop.call_args_list]
    return loop.closed and loop.awaited >= 1 and (loop,) in set_loop_calls and set_loop_calls[-1:] == [(None,)]


@func_case
async def test_matrix_platform(tester: Tester):
    """Matrix 适配器权限等级映射、成员事件与退出清理测试。"""
    await tester.test(_test_matrix_power_levels_map_to_common_permissions, "Matrix 映射房间权限等级")
    await tester.test(_test_matrix_room_member_joined, "Matrix 房间成员加入事件转换测试")
    await tester.test(_test_matrix_room_member_left, "Matrix 房间成员离开事件转换测试")
    await tester.test(_test_matrix_sync_failure_cleans_up_client, "Matrix 同步失败时清理客户端")
    await tester.test(_test_matrix_runner_closes_event_loop, "Matrix 入口关闭事件循环")
    return tester
