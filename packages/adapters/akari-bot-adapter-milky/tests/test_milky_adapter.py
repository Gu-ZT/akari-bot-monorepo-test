"""Milky 适配器单元测试。"""

import os
import tempfile
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from PIL import Image as PILImage
from milky.models import ImageSubType

import akaribot.adapters.milky.context as milky_context
from akaribot.adapters.milky.context import MilkyContextManager, qq_limited_emoji
from akaribot.adapters.milky.features import features as milky_features
from akaribot.adapters.milky.info import client_name, sender_prefix, target_group_prefix
from akaribot.adapters.milky.utils import convert_chain_to_segments
from akaribot.core.builtins.message.chain import MessageChain
from akaribot.core.builtins.message.elements import ImageElement, MentionElement, VideoElement
from akaribot.core.builtins.message.internal import Audio, Image, Plain
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.core.i18n import Locale
from akaribot.testing import Tester, func_case
from akaribot.core.services.session import inject_features


def _png_file() -> str:
    buffer = BytesIO()
    PILImage.new("RGB", (2, 2), "red").save(buffer, format="PNG")
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as image_file:
        image_file.write(buffer.getvalue())
        return image_file.name


def _session(session_id: str, message_id: str | None = None, bot_id: str | None = None) -> SessionInfo:
    session = SessionInfo(
        target_id=f"{target_group_prefix}|123456",
        target_from=target_group_prefix,
        sender_id=f"{sender_prefix}|10001",
        sender_from=sender_prefix,
        client_name=client_name,
        session_id=session_id,
        message_id=message_id,
        locale=Locale("zh_cn"),
        bot_id=bot_id,
    )
    inject_features(session, milky_features)
    return session


def _client() -> SimpleNamespace:
    return SimpleNamespace(
        send_group_message=AsyncMock(return_value=SimpleNamespace(message_seq=42)),
        send_private_message=AsyncMock(return_value=SimpleNamespace(message_seq=42)),
    )


def _segment_types(segments: list) -> list[str]:
    return [segment.type for segment in segments]


async def _test_unavailable_media_elements_are_skipped() -> bool:
    session = _session("milky-unavailable-media")
    client = _client()
    message = MessageChain.assign(
        [
            Image("missing-image-fixture.png"),
            Audio("missing-audio-fixture.mp3"),
            VideoElement.assign("missing-video-fixture.mp4"),
        ]
    )
    with patch.object(milky_context, "milky_bot", new=client):
        result = await MilkyContextManager.send_message(session, message, quote=False)
    return result == [] and client.send_group_message.await_count == 0


async def _test_unavailable_media_keeps_remaining_text() -> bool:
    session = _session("milky-unavailable-media-text")
    client = _client()
    message = MessageChain.assign([Plain("hello"), Image("missing-image-fixture.png")])
    with patch.object(milky_context, "milky_bot", new=client):
        result = await MilkyContextManager.send_message(session, message, quote=False)
    sent = client.send_group_message.await_args.kwargs["message"]
    text = "".join(segment.data.text for segment in sent if segment.type == "text")
    return result == ["42"] and text == "hello"


async def _test_atcode_converts_to_mention_segments() -> bool:
    session = _session("milky-atcode")
    mention_segments = await convert_chain_to_segments(
        session, MessageChain.assign("hi <AT:QQ|10001> bye"), quote=False
    )
    all_segments = await convert_chain_to_segments(session, MessageChain.assign("<AT:QQ|all> hello"), quote=False)
    foreign_segments = await convert_chain_to_segments(session, MessageChain.assign("hi <AT:Other|7> bye"), quote=False)
    element_segments = await convert_chain_to_segments(
        session, MessageChain.assign([MentionElement.assign("QQ|10002")]), quote=False
    )
    # 当前平台的 AT 码会转换为提及段并分隔前后文本，其他平台的 AT 码则保留原样并与前后文本合并。
    return (
        _segment_types(mention_segments) == ["text", "mention", "text"]
        and mention_segments[1].data.user_id == 10001
        and "".join(segment.data.text for segment in mention_segments if segment.type == "text") == "hi  bye"
        and _segment_types(all_segments) == ["mention_all", "text"]
        and _segment_types(foreign_segments) == ["text"]
        and foreign_segments[0].data.text == "hi <AT:Other|7> bye"
        and _segment_types(element_segments) == ["mention"]
        and element_segments[0].data.user_id == 10002
    )


async def _test_image_segment_uses_normal_subtype_and_newline() -> bool:
    image_path = _png_file()
    try:
        session = _session("milky-image-newline")
        segments = await convert_chain_to_segments(
            session, MessageChain.assign([Plain("caption"), ImageElement.assign(image_path)]), quote=False
        )
        return (
            _segment_types(segments) == ["text", "image"]
            and segments[0].data.text == "caption\n"
            and segments[1].data.sub_type == ImageSubType.NORMAL
            and segments[1].data.uri.startswith("base64://")
        )
    finally:
        os.unlink(image_path)


async def _test_quote_uses_message_seq() -> bool:
    session = _session("milky-quote", message_id="1024")
    session.messages = MessageChain.assign("trigger")
    segments = await convert_chain_to_segments(session, MessageChain.assign("reply"), quote=True)
    return _segment_types(segments) == ["reply", "text"] and segments[0].data.message_seq == 1024


async def _test_group_reaction_targets_message_seq() -> bool:
    session = _session("milky-reaction", message_id="1024")
    private_session = SessionInfo(
        target_id="QQ|Private|10001",
        target_from="QQ|Private",
        sender_id=f"{sender_prefix}|10001",
        sender_from=sender_prefix,
        client_name=client_name,
        session_id="milky-reaction-private",
        message_id="1024",
        locale=Locale("zh_cn"),
    )
    client = SimpleNamespace(send_group_message_reaction=AsyncMock(return_value=None))
    with (
        patch.object(milky_context, "milky_bot", new=client),
        patch.object(
            MilkyContextManager,
            "context",
            new={session.session_id: {}, private_session.session_id: {}},
        ),
    ):
        await MilkyContextManager.add_reaction(session, "1024", "🔥")
        await MilkyContextManager.remove_reaction(session, "1024", "🔥")
        await MilkyContextManager.error_signal(session)
        await MilkyContextManager.add_reaction(private_session, "1024", "🔥")
        await MilkyContextManager.add_reaction(session, "not-a-seq", "🔥")
    return [call.kwargs for call in client.send_group_message_reaction.await_args_list] == [
        {"group_id": 123456, "message_seq": 1024, "reaction": "🔥", "is_add": True},
        {"group_id": 123456, "message_seq": 1024, "reaction": "🔥", "is_add": False},
        {"group_id": 123456, "message_seq": 1024, "reaction": qq_limited_emoji, "is_add": True},
    ]


def _group_message_event(segments: list[dict], sender_id: int = 10001) -> dict:
    return {
        "event_type": "message_receive",
        "time": 1700000000,
        "self_id": 12345,
        "data": {
            "message_scene": "group",
            "peer_id": 20001,
            "message_seq": 777,
            "sender_id": sender_id,
            "time": 1700000000,
            "segments": segments,
            "group": {"group_id": 20001, "group_name": "group", "member_count": 2, "max_member_count": 3},
            "group_member": {"user_id": sender_id, "nickname": "nick", "card": "card", "group_id": 20001},
        },
    }


async def _test_message_dispatch_builds_session() -> bool:
    import akaribot.adapters.milky.bot as bot_module

    captured = {}

    async def fake_assign(**kwargs):
        captured.clear()
        captured.update(kwargs)
        return object()

    process = AsyncMock()
    event = _group_message_event(
        [
            {"type": "mention", "data": {"user_id": 12345}},
            {"type": "text", "data": {"text": " ping"}},
        ]
    )
    with (
        patch.object(bot_module, "milky_account", 12345),
        patch.object(bot_module, "enable_tos", False),
        patch.object(bot_module.SessionInfo, "assign", new=fake_assign),
        patch.object(bot_module.Bot, "process_message", new=process),
    ):
        await bot_module.dispatch_event(event)
    texts = "".join(getattr(value, "text", "") for value in captured.get("messages", []).values)
    return (
        process.await_count == 1
        and captured.get("target_id") == f"{target_group_prefix}|20001"
        and captured.get("sender_id") == f"{sender_prefix}|10001"
        and captured.get("is_private") is False
        and captured.get("message_id") == "777"
        and captured.get("sender_name") == "card"
        and captured.get("bot_id") == "12345"
        and texts == " ping"
    )


async def _test_group_message_ignored_when_not_addressed() -> bool:
    import akaribot.adapters.milky.bot as bot_module

    process = AsyncMock()
    plain_event = _group_message_event([{"type": "text", "data": {"text": "hi"}}])
    self_event = _group_message_event(
        [{"type": "mention", "data": {"user_id": 12345}}, {"type": "text", "data": {"text": " hi"}}],
        sender_id=12345,
    )
    with (
        patch.object(bot_module, "milky_account", 12345),
        patch.object(bot_module, "mention_required", True),
        patch.object(bot_module, "enable_tos", False),
        patch.object(bot_module.SessionInfo, "assign", new=AsyncMock()),
        patch.object(bot_module.Bot, "process_message", new=process),
    ):
        await bot_module.dispatch_event(plain_event)
        await bot_module.dispatch_event(self_event)
    return process.await_count == 0


async def _test_sdk_message_model_is_supported() -> bool:
    from akaribot.adapters.milky.utils import to_message_chain
    from milky.models import parse_incoming_message

    message = parse_incoming_message(
        {
            "message_scene": "group",
            "peer_id": 20001,
            "message_seq": 1,
            "sender_id": 10001,
            "time": 1700000000,
            "segments": [
                {"type": "text", "data": {"text": "hi "}},
                {"type": "mention", "data": {"user_id": 12345}},
            ],
            "group": {"group_id": 20001, "group_name": "group", "member_count": 1, "max_member_count": 2},
            "group_member": {
                "user_id": 10001,
                "nickname": "nick",
                "sex": "unknown",
                "group_id": 20001,
                "card": "",
                "title": "",
                "level": 1,
                "role": "member",
                "join_time": 0,
                "last_sent_time": 0,
            },
        }
    )
    chain = await to_message_chain(message)
    return [getattr(element, "text", None) for element in chain.values] == ["hi ", "QQ|12345"]


async def _test_self_mention_is_not_rendered() -> bool:
    session = _session("milky-self-mention", bot_id="10001")
    mention_segments = await convert_chain_to_segments(
        session, MessageChain.assign("hi <AT:QQ|10001> bye"), quote=False
    )
    element_segments = await convert_chain_to_segments(
        session, MessageChain.assign([MentionElement.assign("QQ|10001")]), quote=False
    )
    return (
        _segment_types(mention_segments) == ["text"]
        and mention_segments[0].data.text == "hi  bye"
        and element_segments == []
    )


async def _test_self_mention_is_filtered_from_inbound_message() -> bool:
    import akaribot.adapters.milky.bot as bot_module

    captured = {}

    async def fake_assign(**kwargs):
        captured.clear()
        captured.update(kwargs)
        return object()

    process = AsyncMock()
    event = _group_message_event(
        [
            {"type": "text", "data": {"text": "~echo hi "}},
            {"type": "mention", "data": {"user_id": 12345}},
            {"type": "text", "data": {"text": " there"}},
        ]
    )
    with (
        patch.object(bot_module, "milky_account", 12345),
        patch.object(bot_module, "mention_required", False),
        patch.object(bot_module, "enable_tos", False),
        patch.object(bot_module.SessionInfo, "assign", new=fake_assign),
        patch.object(bot_module.Bot, "process_message", new=process),
    ):
        await bot_module.dispatch_event(event)
    text = captured.get("messages").to_str()
    return "QQ|12345" not in text and "~echo hi" in text and process.await_count == 1


async def _test_only_self_mention_falls_back_to_help() -> bool:
    import akaribot.adapters.milky.bot as bot_module

    captured = {}

    async def fake_assign(**kwargs):
        captured.clear()
        captured.update(kwargs)
        return object()

    process = AsyncMock()
    event = _group_message_event([{"type": "mention", "data": {"user_id": 12345}}])
    with (
        patch.object(bot_module, "milky_account", 12345),
        patch.object(bot_module, "mention_required", False),
        patch.object(bot_module, "enable_tos", False),
        patch.object(bot_module.SessionInfo, "assign", new=fake_assign),
        patch.object(bot_module.Bot, "process_message", new=process),
    ):
        await bot_module.dispatch_event(event)
    text = captured.get("messages").to_str()
    return "QQ|12345" not in text and text.strip().endswith("help") and process.await_count == 1


async def _test_policy_and_unfriendly_actions_use_server_rpc() -> bool:
    import akaribot.adapters.milky.bot as bot_module

    fake_client = SimpleNamespace(
        accept_friend_request=AsyncMock(),
        reject_friend_request=AsyncMock(),
        accept_group_invitation=AsyncMock(),
        reject_group_invitation=AsyncMock(),
        quit_group=AsyncMock(),
    )
    query_policy = AsyncMock(
        side_effect=[
            {"target_blocked": False, "sender_blocked": False, "sender_superuser": False, "sender_trusted": True},
            {"target_blocked": True, "sender_blocked": False, "sender_superuser": False, "sender_trusted": False},
            {"target_blocked": True, "sender_blocked": False, "sender_superuser": False, "sender_trusted": False},
        ]
    )
    record_action = AsyncMock(
        side_effect=[
            {"triggered": False, "muted": False, "sender_superuser": False, "recorded_count": 1, "target_ids": []},
            {"triggered": True, "muted": True, "sender_superuser": False, "recorded_count": 1, "target_ids": []},
            {"triggered": True, "muted": False, "sender_superuser": False, "recorded_count": 1, "target_ids": []},
        ]
    )
    tos_report = AsyncMock()
    send_msg = AsyncMock()

    with (
        patch.object(bot_module, "milky_bot", new=fake_client),
        patch.object(bot_module, "milky_account", 12345),
        patch.object(bot_module, "enable_tos", True),
        patch.object(bot_module, "client_retired", False),
        patch.object(bot_module, "_tos_report", new=tos_report),
        patch.object(bot_module.MilkyContextManager, "send_message", new=send_msg),
        patch.object(bot_module.MilkyConfig, "qq_allow_approve_group_invite", True),
        patch.object(bot_module.ServerAPI, "query_union_policy", new=query_policy),
        patch.object(bot_module.ServerAPI, "record_unfriendly_action", new=record_action),
    ):
        await bot_module.friend_request_handler({"data": {"initiator_uid": "u1", "initiator_id": 101}})
        await bot_module.group_invitation_handler({"data": {"group_id": 202, "invitation_seq": 9, "initiator_id": 102}})
        await bot_module._enforce_group_blocklist(_session("milky-block"), "group", 202)
        await bot_module.group_mute_handler(
            {"data": {"user_id": 12345, "group_id": 202, "operator_id": 103, "duration": 60}}
        )
        await bot_module.group_mute_handler(
            {"data": {"user_id": 12345, "group_id": 202, "operator_id": 103, "duration": 259200}}
        )
        await bot_module.group_member_decrease_handler(
            {"data": {"user_id": 12345, "group_id": 202, "operator_id": 104}}
        )

    return (
        fake_client.accept_friend_request.await_count == 1
        and fake_client.reject_group_invitation.await_count == 1
        and send_msg.await_count == 1
        and fake_client.quit_group.await_count == 2
        and tos_report.await_count == 2
        and query_policy.await_args_list[2].kwargs
        == {"target_id": f"{target_group_prefix}|202", "create_target": False}
        and record_action.await_args_list[0].kwargs["check_mute"] is True
        and record_action.await_args_list[1].kwargs["check_mute"] is False
        and record_action.await_args_list[2].kwargs["action"] == "kick"
    )


@func_case
async def test_milky_adapter(tester: Tester):
    """Milky 适配器消息转换、事件分发与策略处理测试。"""
    await tester.test(_test_unavailable_media_elements_are_skipped, "Milky 跳过不可用的媒体元素")
    await tester.test(_test_unavailable_media_keeps_remaining_text, "Milky 媒体不可用时保留文本")
    await tester.test(_test_atcode_converts_to_mention_segments, "Milky AT 码转换为提及段")
    await tester.test(_test_image_segment_uses_normal_subtype_and_newline, "Milky 图片段携带 sub_type 与换行")
    await tester.test(_test_quote_uses_message_seq, "Milky 引用消息使用消息序列号")
    await tester.test(_test_self_mention_is_not_rendered, "Milky 出站消息过滤自身提及")
    await tester.test(_test_self_mention_is_filtered_from_inbound_message, "Milky 入站消息过滤自身提及")
    await tester.test(_test_only_self_mention_falls_back_to_help, "Milky 仅提及机器人自身时回退至帮助命令")
    await tester.test(_test_group_reaction_targets_message_seq, "Milky 表情回应使用消息序列号")
    await tester.test(_test_message_dispatch_builds_session, "Milky 消息事件组装会话")
    await tester.test(_test_group_message_ignored_when_not_addressed, "Milky 忽略未提及机器人的群聊消息与自身消息")
    await tester.test(_test_sdk_message_model_is_supported, "Milky 兼容 SDK 消息模型")
    await tester.test(_test_policy_and_unfriendly_actions_use_server_rpc, "Milky 通过服务端 RPC 执行策略查询与违规记录")
    return tester
