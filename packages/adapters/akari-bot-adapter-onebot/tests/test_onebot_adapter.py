"""OneBot 适配器单元测试。"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import akaribot.adapters.onebot.bot as onebot_bot
import akaribot.adapters.onebot.context as onebot_context
from akaribot.adapters.onebot.context import OneBotContextManager
from akaribot.adapters.onebot.features import features as onebot_features
from akaribot.adapters.onebot.info import client_name, sender_prefix, target_group_prefix
from akaribot.core.builtins.message.chain import MessageChain
from akaribot.core.builtins.message.elements import MentionElement, VideoElement
from akaribot.core.builtins.message.internal import Audio, Image, Plain
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.core.i18n import Locale
from akaribot.core.services.session import inject_features
from akaribot.testing import Tester, func_case


def _session(session_id: str, bot_id: str | None = None) -> SessionInfo:
    session = SessionInfo(
        target_id=f"{target_group_prefix}|123456",
        target_from=target_group_prefix,
        sender_id=f"{sender_prefix}|10001",
        sender_from=sender_prefix,
        client_name=client_name,
        session_id=session_id,
        locale=Locale("zh_cn"),
        bot_id=bot_id,
    )
    inject_features(session, onebot_features)
    return session


def _client() -> SimpleNamespace:
    return SimpleNamespace(
        send_group_msg=AsyncMock(return_value={"message_id": 42}),
        send_private_msg=AsyncMock(return_value={"message_id": 42}),
        call_action=AsyncMock(return_value=[]),
    )


async def _test_unavailable_media_elements_are_skipped() -> bool:
    session = _session("onebot-unavailable-media")
    client = _client()
    message = MessageChain.assign(
        [
            Image("missing-image-fixture.png"),
            Audio("missing-audio-fixture.mp3"),
            VideoElement.assign("missing-video-fixture.mp4"),
        ]
    )
    with patch.object(onebot_context, "aiocqhttp_bot", new=client):
        result = await OneBotContextManager.send_message(session, message, quote=False)
    return result == [] and client.send_group_msg.await_count == 0


async def _test_unavailable_media_keeps_remaining_text() -> bool:
    session = _session("onebot-unavailable-media-text")
    client = _client()
    message = MessageChain.assign([Plain("hello"), Image("missing-image-fixture.png")])
    with patch.object(onebot_context, "aiocqhttp_bot", new=client):
        result = await OneBotContextManager.send_message(session, message, quote=False)
    sent = client.send_group_msg.await_args.kwargs["message"]
    return result == ["42"] and sent.extract_plain_text() == "hello"


async def _test_self_mentions_are_filtered_from_inbound_message() -> bool:
    cases = [
        "~echo hi [CQ:at,qq=999] there",
        [
            {"type": "text", "data": {"text": "~echo hi"}},
            {"type": "at", "data": {"qq": "999"}},
            {"type": "text", "data": {"text": "there"}},
        ],
    ]
    for message in cases:
        assigned = SimpleNamespace()
        assign = AsyncMock(return_value=assigned)
        process = AsyncMock()
        event = SimpleNamespace(
            message=message,
            detail_type="group",
            group_id=123,
            user_id=222,
            self_id=999,
            message_id=456,
            sender={"nickname": "member"},
        )
        with (
            patch.object(onebot_bot, "mention_required", False),
            patch.object(onebot_bot.SessionInfo, "assign", new=assign),
            patch.object(onebot_bot.Bot, "process_message", new=process),
        ):
            await onebot_bot.message_handler(event)
        text = assign.await_args.kwargs["messages"].to_str()
        if "QQ|999" in text or "~echo hi" not in text or process.await_count != 1:
            return False
    return True


async def _test_only_self_mention_falls_back_to_help() -> bool:
    assigned = SimpleNamespace()
    assign = AsyncMock(return_value=assigned)
    process = AsyncMock()
    event = SimpleNamespace(
        message="[CQ:at,qq=999]",
        detail_type="group",
        group_id=123,
        user_id=222,
        self_id=999,
        message_id=456,
        sender={"nickname": "member"},
    )
    with (
        patch.object(onebot_bot, "mention_required", False),
        patch.object(onebot_bot.SessionInfo, "assign", new=assign),
        patch.object(onebot_bot.Bot, "process_message", new=process),
    ):
        await onebot_bot.message_handler(event)
    text = assign.await_args.kwargs["messages"].to_str()
    return "QQ|999" not in text and text.strip().endswith("help") and process.await_count == 1


async def _test_self_mentions_are_not_rendered_outbound() -> bool:
    session = _session("onebot-self-mention", bot_id="999")
    client = _client()
    message = MessageChain.assign(
        [
            Plain("hi "),
            MentionElement.assign("QQ|999"),
            Plain("<AT:QQ|999>"),
            MentionElement.assign("QQ|10001"),
            Plain(" bye"),
        ]
    )
    with patch.object(onebot_context, "aiocqhttp_bot", new=client):
        result = await OneBotContextManager.send_message(session, message, quote=False)
    sent = client.send_group_msg.await_args.kwargs["message"]
    serialized = str(sent)
    plain = sent.extract_plain_text()
    return (
        result == ["42"]
        and "[CQ:at,qq=999]" not in serialized
        and "[CQ:at,qq=10001]" in serialized
        and "hi" in plain
        and "bye" in plain
    )


async def _test_self_mention_only_message_is_not_sent() -> bool:
    session = _session("onebot-self-mention-only", bot_id="999")
    client = _client()
    message = MessageChain.assign([MentionElement.assign("QQ|999")])
    with patch.object(onebot_context, "aiocqhttp_bot", new=client):
        result = await OneBotContextManager.send_message(session, message, quote=False)
    return result == [] and client.send_group_msg.await_count == 0


async def _test_policy_and_unfriendly_actions_use_server_rpc() -> bool:
    fake_client = SimpleNamespace(
        call_action=AsyncMock(),
        send=AsyncMock(),
    )
    query_policy = AsyncMock(
        side_effect=[
            {"target_blocked": False, "sender_blocked": True, "sender_superuser": False, "sender_trusted": False},
            {"target_blocked": True, "sender_blocked": False, "sender_superuser": False, "sender_trusted": False},
            {"target_blocked": True, "sender_blocked": False, "sender_superuser": False, "sender_trusted": False},
        ]
    )
    record_action = AsyncMock(
        side_effect=[
            {"triggered": True, "muted": True, "sender_superuser": False, "recorded_count": 1, "target_ids": []},
            {"triggered": True, "muted": False, "sender_superuser": False, "recorded_count": 1, "target_ids": []},
        ]
    )
    tos_report = AsyncMock()

    with (
        patch.object(onebot_bot, "aiocqhttp_bot", new=fake_client),
        patch.object(onebot_bot, "enable_tos", True),
        patch.object(onebot_bot, "client_retired", False),
        patch.object(onebot_bot, "_tos_report", new=tos_report),
        patch.object(onebot_bot.AiocqhttpConfig, "qq_allow_approve_friend", True),
        patch.object(onebot_bot.AiocqhttpConfig, "qq_allow_approve_group_invite", True),
        patch.object(onebot_bot.ServerAPI, "query_union_policy", new=query_policy),
        patch.object(onebot_bot.ServerAPI, "record_unfriendly_action", new=record_action),
    ):
        friend_res = await onebot_bot._friend_request_handler(SimpleNamespace(user_id=101))
        invite_res = await onebot_bot._group_invite_handler(SimpleNamespace(user_id=102, group_id=202))
        await onebot_bot._group_blocklist_handler(SimpleNamespace(group_id=202))
        await onebot_bot._group_ban_handler(
            SimpleNamespace(sub_type="ban", user_id=999, self_id=999, operator_id=103, group_id=202, duration=259200)
        )
        await onebot_bot._group_decrease_handler(SimpleNamespace(sub_type="kick_me", operator_id=104, group_id=202))

    actions = [(call.args[0], call.kwargs) for call in fake_client.call_action.await_args_list]
    return (
        friend_res == {"approve": False}
        and invite_res == {"approve": False}
        and fake_client.send.await_count == 1
        and tos_report.await_count == 2
        and ("set_group_leave", {"group_id": 202}) in actions
        and ("delete_friend", {"friend_id": 103}) in actions
        and ("delete_friend", {"friend_id": 104}) in actions
        and record_action.await_args_list[0].kwargs["check_mute"] is False
        and record_action.await_args_list[1].kwargs["action"] == "kick"
    )


@func_case
async def test_onebot_adapter(tester: Tester):
    """OneBot 适配器媒体处理、自身提及过滤与策略调用测试。"""
    await tester.test(_test_unavailable_media_elements_are_skipped, "OneBot 跳过不可用的媒体元素")
    await tester.test(_test_unavailable_media_keeps_remaining_text, "OneBot 媒体不可用时保留剩余文本")
    await tester.test(_test_self_mentions_are_filtered_from_inbound_message, "OneBot 过滤入站消息中的机器人自身提及")
    await tester.test(_test_only_self_mention_falls_back_to_help, "OneBot 仅 @ 机器人自身时回退至帮助命令")
    await tester.test(_test_self_mentions_are_not_rendered_outbound, "OneBot 过滤出站消息中的机器人自身提及")
    await tester.test(_test_self_mention_only_message_is_not_sent, "OneBot 消息仅提及机器人自身时跳过发送")
    await tester.test(
        _test_policy_and_unfriendly_actions_use_server_rpc, "OneBot 策略查询与违规记录通过服务端 RPC 执行"
    )
    return tester
