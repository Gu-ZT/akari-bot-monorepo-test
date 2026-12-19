"""KOOK 适配器状态、权限组、API、表情回应、成员事件与退出清理单元测试。"""

import importlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, call, patch

from akaribot.adapters.kook import events as kook_events
from akaribot.adapters.kook.info import target_group_prefix
from akaribot.core.builtins.message.chain import MessageChain
from akaribot.core.builtins.message.internal import Audio, Image, Mention, Plain
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.testing import Tester, func_case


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


async def _test_kook_role_and_channel_overrides_are_preserved() -> bool:
    with patch("khl.Bot", return_value=SimpleNamespace()):
        kook_context = importlib.import_module("akaribot.adapters.kook.context")

    class FakeChannel:
        async def fetch_permission(self):
            return SimpleNamespace(
                sync=True,
                roles=[SimpleNamespace(role_id=1, allow=2, deny=4)],
                users=[],
            )

    role = SimpleNamespace(id=1, permissions=1, has_permission=lambda bit: bit == 0)
    guild = SimpleNamespace(
        id="guild",
        master_id="owner",
        fetch_user=AsyncMock(return_value=SimpleNamespace(roles=[1])),
        fetch_roles=AsyncMock(return_value=[role]),
    )
    session = SessionInfo(
        target_id=f"{target_group_prefix}|channel",
        target_from=target_group_prefix,
        client_name="KOOK",
        session_id="bot-state-kook",
    )
    with (
        patch.object(
            kook_context,
            "bot",
            SimpleNamespace(client=SimpleNamespace(fetch_me=AsyncMock(return_value=SimpleNamespace(id="bot")))),
        ),
        patch.object(kook_context, "get_guild", new=AsyncMock(return_value=guild)),
        patch.object(kook_context, "get_channel", new=AsyncMock(return_value=FakeChannel())),
        patch.object(kook_context, "PublicChannel", FakeChannel),
    ):
        state = await kook_context.KOOKContextManager.check_bot_state(session)
    return (
        state.joined is True
        and state.is_admin is True
        and state.can_send_messages is None
        and state.permissions["role_permissions"] == {"1": 1}
        and state.raw["channel_permissions"]["role_overwrites"] == [{"role_id": "1", "allow": 2, "deny": 4}]
    )


async def _test_kook_permission_groups():
    with patch("khl.Bot", return_value=SimpleNamespace()):
        from akaribot.adapters.kook.context import KOOKContextManager

    guild = SimpleNamespace(id="123", grant_role=AsyncMock(), revoke_role=AsyncMock())
    session = SessionInfo(
        target_id="KOOK|Guild|123",
        target_from="KOOK|Guild",
        client_name="KOOK",
    )

    with patch("akaribot.adapters.kook.context.get_guild", new=AsyncMock(return_value=guild)):
        await KOOKContextManager.grant_permission_group(session, ["KOOK|User|1", "KOOK|User|2"], ["10", "20"])
        await KOOKContextManager.revoke_permission_group(session, "KOOK|User|1", "10")

    return (
        guild.grant_role.await_args_list[0].args == ("1", "10")
        and guild.grant_role.await_args_list[-1].args == ("2", "20")
        and guild.grant_role.await_count == 4
        and guild.revoke_role.await_args.args == ("1", "10")
    )


async def _test_kook_call_api_rejects_business_error():
    fake_client = ModuleType("akaribot.adapters.kook.client")
    fake_client.bot = SimpleNamespace()
    fake_client.token = "test"
    previous_client = sys.modules.get("akaribot.adapters.kook.client")
    previous_context = sys.modules.pop("akaribot.adapters.kook.context", None)
    sys.modules["akaribot.adapters.kook.client"] = fake_client

    class FakeHTTPClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def post(self, *args, **kwargs):
            return SimpleNamespace(status_code=200, text='{"code": 40000, "message": "denied"}')

    try:
        kook_context = importlib.import_module("akaribot.adapters.kook.context")
        with patch.object(kook_context.httpx, "AsyncClient", new=FakeHTTPClient):
            try:
                await kook_context.call_api("message/delete", msg_id="1")
            except ValueError as exc:
                return exc.args == ({"code": 40000, "message": "denied"},)
        return False
    finally:
        sys.modules.pop("akaribot.adapters.kook.context", None)
        if previous_context is not None:
            sys.modules["akaribot.adapters.kook.context"] = previous_context
        if previous_client is None:
            sys.modules.pop("akaribot.adapters.kook.client", None)
        else:
            sys.modules["akaribot.adapters.kook.client"] = previous_client


async def _test_kook_media_upload_closes_files():
    opened_files = []

    async def create_asset(file):
        opened_files.append(file)
        return "https://asset"

    channel = SimpleNamespace(send=AsyncMock(side_effect=[{"msg_id": "image"}, {"msg_id": "audio"}]))
    fake_client = ModuleType("akaribot.adapters.kook.client")
    fake_client.bot = SimpleNamespace(
        client=SimpleNamespace(fetch_public_channel=AsyncMock(return_value=channel)),
        create_asset=create_asset,
    )
    fake_client.token = "test"
    previous_client = sys.modules.get("akaribot.adapters.kook.client")
    previous_context = sys.modules.pop("akaribot.adapters.kook.context", None)
    sys.modules["akaribot.adapters.kook.client"] = fake_client
    try:
        kook_context = importlib.import_module("akaribot.adapters.kook.context")
        with TemporaryDirectory() as directory:
            image_path = Path(directory) / "image.png"
            audio_path = Path(directory) / "audio.ogg"
            image_path.write_bytes(b"image")
            audio_path.write_bytes(b"audio")
            session = SessionInfo(
                target_id="KOOK|Group|1",
                target_from="KOOK|Group",
                sender_id="KOOK|Client|1",
                sender_from="KOOK|Client",
                client_name="KOOK",
                session_id="kook-media-close",
                support_image=True,
                support_audio=True,
            )
            result = await kook_context.KOOKContextManager.send_message(
                session,
                MessageChain.assign([Image(image_path), Audio(audio_path)]),
                quote=False,
            )
            files_closed = len(opened_files) == 2 and all(file.closed for file in opened_files)
            # Windows 环境下 TemporaryDirectory 无法删除仍处于占用状态的媒体文件。
            # 检查文件关闭状态后主动关闭尚未释放的文件，避免清理异常掩盖实际失败结果。
            for file in opened_files:
                if not file.closed:
                    file.close()
        return result == ["image", "audio"] and files_closed
    finally:
        for file in opened_files:
            if not file.closed:
                file.close()
        sys.modules.pop("akaribot.adapters.kook.context", None)
        if previous_context is not None:
            sys.modules["akaribot.adapters.kook.context"] = previous_context
        if previous_client is None:
            sys.modules.pop("akaribot.adapters.kook.client", None)
        else:
            sys.modules["akaribot.adapters.kook.client"] = previous_client


async def _test_kook_send_failure_returns_empty():
    channel = SimpleNamespace(send=AsyncMock(side_effect=RuntimeError("send failed")))
    fake_client = ModuleType("akaribot.adapters.kook.client")
    fake_client.bot = SimpleNamespace(client=SimpleNamespace(fetch_public_channel=AsyncMock(return_value=channel)))
    fake_client.token = "test"
    previous_client = sys.modules.get("akaribot.adapters.kook.client")
    previous_context = sys.modules.pop("akaribot.adapters.kook.context", None)
    sys.modules["akaribot.adapters.kook.client"] = fake_client
    try:
        kook_context = importlib.import_module("akaribot.adapters.kook.context")
        session = SessionInfo(
            target_id="KOOK|Group|1",
            target_from="KOOK|Group",
            sender_id="KOOK|Client|1",
            sender_from="KOOK|Client",
            client_name="KOOK",
            session_id="kook-send-failure",
        )
        try:
            result = await kook_context.KOOKContextManager.send_message(
                session,
                MessageChain.assign("hello"),
                quote=False,
            )
        except Exception:
            return False
        return result == []
    finally:
        sys.modules.pop("akaribot.adapters.kook.context", None)
        if previous_context is not None:
            sys.modules["akaribot.adapters.kook.context"] = previous_context
        if previous_client is None:
            sys.modules.pop("akaribot.adapters.kook.client", None)
        else:
            sys.modules["akaribot.adapters.kook.client"] = previous_client


async def _test_kook_reaction_event_uses_fetched_channel():
    channel = SimpleNamespace(send=AsyncMock(return_value={"msg_id": "sent"}))
    fake_client = ModuleType("akaribot.adapters.kook.client")
    fake_client.bot = SimpleNamespace(client=SimpleNamespace(fetch_public_channel=AsyncMock(return_value=channel)))
    fake_client.token = "test"
    previous_client = sys.modules.get("akaribot.adapters.kook.client")
    previous_context = sys.modules.pop("akaribot.adapters.kook.context", None)
    sys.modules["akaribot.adapters.kook.client"] = fake_client
    try:
        kook_context = importlib.import_module("akaribot.adapters.kook.context")
        session = SessionInfo(
            target_id="KOOK|Group|1",
            target_from="KOOK|Group",
            sender_id="KOOK|Client|1",
            sender_from="KOOK|Client",
            client_name="KOOK",
            session_id="kook-reaction-context",
            message_id="reaction-event-id",
            reply_id="origin-message-id",
        )
        reaction_ctx = kook_context.KOOKReactionContext(
            origin_message_id="origin-message-id",
            emoji="✅",
            user_id="42",
        )
        api = AsyncMock()
        with (
            patch.object(kook_context.KOOKContextManager, "context", new={session.session_id: reaction_ctx}),
            patch.object(kook_context, "get_channel", new=AsyncMock(return_value=channel)),
            patch.object(kook_context, "call_api", new=api),
        ):
            result = await kook_context.KOOKContextManager.send_message(
                session,
                MessageChain.assign("hello"),
                quote=True,
            )
            await kook_context.KOOKContextManager.delete_message(session, session.message_id)
            await kook_context.KOOKContextManager.add_reaction(session, session.message_id, "🔥")
            await kook_context.KOOKContextManager.remove_reaction(session, session.message_id, "🔥")
        return (
            result == ["sent"]
            and channel.send.await_args == call("hello", quote="origin-message-id")
            and api.await_args_list
            == [
                call(
                    "message/delete-reaction",
                    msg_id="origin-message-id",
                    emoji="✅",
                    user_id="42",
                ),
                call("message/add-reaction", msg_id="origin-message-id", emoji="🔥"),
                call("message/delete-reaction", msg_id="origin-message-id", emoji="🔥"),
            ]
        )
    finally:
        sys.modules.pop("akaribot.adapters.kook.context", None)
        if previous_context is not None:
            sys.modules["akaribot.adapters.kook.context"] = previous_context
        if previous_client is None:
            sys.modules.pop("akaribot.adapters.kook.client", None)
        else:
            sys.modules["akaribot.adapters.kook.client"] = previous_client


async def _test_kook_reaction_entry_preserves_event_and_origin_ids():
    assigned = SimpleNamespace()
    assign = AsyncMock(return_value=assigned)
    process = AsyncMock()
    event = SimpleNamespace(
        id="reaction-event-id",
        extra={
            "body": {
                "user_id": "42",
                "channel_id": "channel-id",
                "msg_id": "origin-message-id",
                "emoji": {"id": "✅"},
            }
        },
    )
    event_bot = SimpleNamespace(client=SimpleNamespace(me=SimpleNamespace(id="bot-id")))

    def register_handler(*args, **kwargs):
        return lambda func: func

    adapter_bot = SimpleNamespace(
        me=SimpleNamespace(id="bot-id"),
        client=SimpleNamespace(me=SimpleNamespace(id="bot-id")),
        on_message=register_handler,
        on_event=register_handler,
        on_startup=register_handler,
    )
    fake_client = ModuleType("akaribot.adapters.kook.client")
    fake_client.bot = adapter_bot
    fake_client.token = "test"
    previous_client = sys.modules.get("akaribot.adapters.kook.client")
    previous_context = sys.modules.pop("akaribot.adapters.kook.context", None)
    previous_bot_module = sys.modules.pop("akaribot.adapters.kook.bot", None)
    sys.modules["akaribot.adapters.kook.client"] = fake_client
    try:
        kook_bot_module = importlib.import_module("akaribot.adapters.kook.bot")
        with (
            patch.object(kook_bot_module, "ignored_sender", new=[]),
            patch.object(kook_bot_module.SessionInfo, "assign", new=assign),
            patch.object(kook_bot_module.Bot, "process_message", new=process),
        ):
            await kook_bot_module.add_reaction(event_bot, event)
            await kook_bot_module.add_reaction(
                event_bot,
                SimpleNamespace(
                    id="invalid-reaction-event-id",
                    extra={"body": {"user_id": "42", "channel_id": "channel-id", "emoji": {"id": "✅"}}},
                ),
            )

        context = process.await_args.args[1]
        return (
            process.await_args.args[0] is assigned
            and assign.await_count == 1
            and process.await_count == 1
            and assign.await_args.kwargs["message_id"] == "reaction-event-id"
            and assign.await_args.kwargs["reply_id"] == "origin-message-id"
            and context.origin_message_id == "origin-message-id"
            and context.emoji == "✅"
            and context.user_id == "42"
        )
    finally:
        sys.modules.pop("akaribot.adapters.kook.bot", None)
        sys.modules.pop("akaribot.adapters.kook.context", None)
        if previous_bot_module is not None:
            sys.modules["akaribot.adapters.kook.bot"] = previous_bot_module
        if previous_context is not None:
            sys.modules["akaribot.adapters.kook.context"] = previous_context
        if previous_client is None:
            sys.modules.pop("akaribot.adapters.kook.client", None)
        else:
            sys.modules["akaribot.adapters.kook.client"] = previous_client


async def _test_kook_private_reaction_uses_direct_message_api():
    channel = SimpleNamespace(send=AsyncMock(return_value={"msg_id": "sent"}))
    fake_client = ModuleType("akaribot.adapters.kook.client")
    fake_client.bot = SimpleNamespace(client=SimpleNamespace(fetch_user=AsyncMock(return_value=channel)))
    fake_client.token = "test"
    previous_client = sys.modules.get("akaribot.adapters.kook.client")
    previous_context = sys.modules.pop("akaribot.adapters.kook.context", None)
    sys.modules["akaribot.adapters.kook.client"] = fake_client
    try:
        kook_context = importlib.import_module("akaribot.adapters.kook.context")
        session = SessionInfo(
            target_id="KOOK|Person|42",
            target_from="KOOK|Person",
            sender_id="KOOK|Client|42",
            sender_from="KOOK|Client",
            client_name="KOOK",
            session_id="kook-private-reaction",
            message_id="private-reaction-event-id",
            reply_id="private-origin-message-id",
            is_private=True,
        )
        reaction_ctx = kook_context.KOOKReactionContext(
            origin_message_id="private-origin-message-id",
            emoji="✅",
            user_id="42",
        )
        api = AsyncMock()
        with (
            patch.object(kook_context.KOOKContextManager, "context", new={session.session_id: reaction_ctx}),
            patch.object(kook_context, "get_channel", new=AsyncMock(return_value=channel)),
            patch.object(kook_context, "call_api", new=api),
        ):
            result = await kook_context.KOOKContextManager.send_message(
                session,
                MessageChain.assign("hello"),
                quote=True,
            )
            await kook_context.KOOKContextManager.delete_message(session, session.message_id)
            await kook_context.KOOKContextManager.add_reaction(session, session.message_id, "🔥")
            await kook_context.KOOKContextManager.remove_reaction(session, session.message_id, "🔥")
        return (
            result == ["sent"]
            and channel.send.await_args == call("hello", quote="private-origin-message-id")
            and api.await_args_list
            == [
                call(
                    "direct-message/delete-reaction",
                    msg_id="private-origin-message-id",
                    emoji="✅",
                    user_id="42",
                ),
                call("direct-message/add-reaction", msg_id="private-origin-message-id", emoji="🔥"),
                call("direct-message/delete-reaction", msg_id="private-origin-message-id", emoji="🔥"),
            ]
        )
    finally:
        sys.modules.pop("akaribot.adapters.kook.context", None)
        if previous_context is not None:
            sys.modules["akaribot.adapters.kook.context"] = previous_context
        if previous_client is None:
            sys.modules.pop("akaribot.adapters.kook.client", None)
        else:
            sys.modules["akaribot.adapters.kook.client"] = previous_client


async def _test_kook_preserves_ids_before_send_failure():
    channel = SimpleNamespace(send=AsyncMock(side_effect=[{"msg_id": "first"}, RuntimeError("send failed")]))
    fake_client = ModuleType("akaribot.adapters.kook.client")
    fake_client.bot = SimpleNamespace(client=SimpleNamespace(fetch_public_channel=AsyncMock(return_value=channel)))
    fake_client.token = "test"
    previous_client = sys.modules.get("akaribot.adapters.kook.client")
    previous_context = sys.modules.pop("akaribot.adapters.kook.context", None)
    sys.modules["akaribot.adapters.kook.client"] = fake_client
    try:
        kook_context = importlib.import_module("akaribot.adapters.kook.context")
        session = SessionInfo(
            target_id="KOOK|Group|1",
            target_from="KOOK|Group",
            sender_id="KOOK|Client|1",
            sender_from="KOOK|Client",
            client_name="KOOK",
            session_id="kook-partial-send",
            support_mention=True,
        )
        result = await kook_context.KOOKContextManager.send_message(
            session,
            MessageChain.assign([Plain("hello"), Mention("KOOK|2")]),
            quote=False,
        )
        return result == ["first"] and channel.send.await_count == 2
    finally:
        sys.modules.pop("akaribot.adapters.kook.context", None)
        if previous_context is not None:
            sys.modules["akaribot.adapters.kook.context"] = previous_context
        if previous_client is None:
            sys.modules.pop("akaribot.adapters.kook.client", None)
        else:
            sys.modules["akaribot.adapters.kook.client"] = previous_client


async def _test_kook_guild_member_joined():
    result, event = await _capture_event(
        kook_events,
        kook_events.guild_member_joined,
        "user-2",
        "guild-2",
        1787040000000,
        "event-2",
    )
    json.dumps(event["data"])
    return result == "task-id" and _event_matches(
        event,
        {
            "event_name": "guild_member_joined",
            "target_id": "KOOK|Guild|guild-2",
            "target_from": "KOOK|Guild",
            "client_name": "KOOK",
            "sender_id": "KOOK|User|user-2",
            "sender_from": "KOOK|User",
            "data": {"joined_at": 1787040000000, "event_id": "event-2"},
        },
    )


async def _test_kook_shutdown_cleans_core_and_http_session():
    try:
        kook_lifecycle = importlib.import_module("akaribot.adapters.kook.lifecycle")
    except ModuleNotFoundError:
        return False

    cleanup = AsyncMock()
    session = SimpleNamespace(close=AsyncMock())
    requester = SimpleNamespace(_cs=session)
    bot = SimpleNamespace(client=SimpleNamespace(gate=SimpleNamespace(requester=requester)))
    with patch.object(kook_lifecycle, "client_cleanup", new=cleanup):
        await kook_lifecycle.shutdown(bot)
    return cleanup.await_count == 1 and session.close.await_count == 1 and requester._cs is None


@func_case
async def test_kook_platform(tester: Tester):
    """KOOK 适配器状态映射、权限组、API、表情回应、成员事件与退出清理测试。"""
    await tester.test(_test_kook_role_and_channel_overrides_are_preserved, "KOOK 保留角色与频道权限覆盖")
    await tester.test(_test_kook_permission_groups, "KOOK 权限组授予与移除测试")
    await tester.test(_test_kook_call_api_rejects_business_error, "KOOK API 拒绝业务错误响应")
    await tester.test(_test_kook_media_upload_closes_files, "KOOK 媒体上传关闭文件句柄")
    await tester.test(_test_kook_send_failure_returns_empty, "KOOK 发送异常返回空消息 ID")
    await tester.test(
        _test_kook_reaction_event_uses_fetched_channel,
        "KOOK 表情回应区分事件、原消息与用户回应",
    )
    await tester.test(
        _test_kook_reaction_entry_preserves_event_and_origin_ids,
        "KOOK 表情回应入口保留事件与原消息 ID",
    )
    await tester.test(
        _test_kook_private_reaction_uses_direct_message_api,
        "KOOK 私聊表情回应调用私聊 API",
    )
    await tester.test(_test_kook_preserves_ids_before_send_failure, "KOOK 部分发送失败时保留已发送消息 ID")
    await tester.test(_test_kook_guild_member_joined, "KOOK 服务器成员加入事件转换测试")
    await tester.test(_test_kook_shutdown_cleans_core_and_http_session, "KOOK 退出时清理核心客户端与 HTTP 会话")
    return tester
