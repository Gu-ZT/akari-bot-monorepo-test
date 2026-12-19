"""akaribot.modules.core.common_tools.bind 的 bind start 私聊与群聊分支单元测试（需要数据库）。"""

import asyncio
from unittest.mock import AsyncMock, patch

import akaribot.modules.core.common_tools.bind as bind
from akaribot.modules.core.common_tools._union_merge import generate_code
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.core.builtins.session.internal import MessageSession
from akaribot.core.constants.exceptions import SessionFinished
from akaribot.core.database.models import SenderUnionInfo, TargetUnionInfo
from akaribot.core.queue.contracts import PlatformAPI
from akaribot.testing import func_case, Tester


async def _session(prefix: str, is_private: bool) -> MessageSession:
    session_info = await SessionInfo.assign(
        target_id=f"{prefix}|X|1",
        target_from=f"{prefix}|X",
        client_name=prefix,
        sender_id=f"{prefix}|1",
        is_private=is_private,
        create=True,
    )
    return MessageSession(session_info=session_info)


def _issue_private_code(msg: MessageSession) -> dict:
    # 以私聊身份生成一枚绑定码并立即提取，返回绑定码所携带的会话信息。
    code = generate_code(
        bind._sender_bind_codes,
        msg.session_info.sender_union_info.union_id,
        msg.session_info.sender_id,
        {"target_union_id": msg.session_info.target_union_info.union_id, "is_private": True},
    )
    return bind._take_code(code)[1]


def _answer_confirm(result: bool):
    # 将 `wait_confirm` 固定为指定答复，避免触发交互流程。
    return patch.object(MessageSession, "wait_confirm", new=lambda self, *a, **k: asyncio.sleep(0, result=result))


async def _test_private_binds_both_unions():
    try:
        initiator = await _session("BINDA", True)
        entry = _issue_private_code(initiator)
        send = AsyncMock(return_value=["bind-success"])
        try:
            # 当前用例验证真实数据库合并逻辑。模拟平台接收最终的成功提示信息。
            with _answer_confirm(True), patch.object(PlatformAPI, "send_message", new=send):
                await bind._bind_private(await _session("BINDB", True), entry)
        except SessionFinished:
            pass

        # 私聊中的发送者身份与私聊场景应当同时合并，否则部分数据仍会残留在原有分组中。
        senders = [(await SenderUnionInfo.resolve_union(f"{p}|1")).union_id for p in ("BINDA", "BINDB")]
        targets = [(await TargetUnionInfo.resolve_union(f"{p}|X|1")).union_id for p in ("BINDA", "BINDB")]
        send.assert_awaited_once()
        sent_keys = {getattr(element, "key", None) for element in send.await_args.args[1].values}
        return (
            senders[0] == senders[1]
            and targets[0] == targets[1]
            and {"core.message.bind.self.success", "core.message.bind.target.success"} <= sent_keys
        )

    except Exception:
        return False


async def _test_cancel_leaves_nothing_bound():
    try:
        initiator = await _session("BINDC", True)
        current = await _session("BINDD", True)
        before = (
            initiator.session_info.sender_union_info.union_id,
            initiator.session_info.target_union_info.union_id,
            current.session_info.sender_union_info.union_id,
            current.session_info.target_union_info.union_id,
        )
        entry = _issue_private_code(initiator)
        try:
            with _answer_confirm(False):
                await bind._bind_private(current, entry)
        except SessionFinished:
            pass

        # 2 次合并共用 1 次确认，取消后不应处于仅完成部分绑定的中间状态。
        after = (
            (await SenderUnionInfo.resolve_union("BINDC|1")).union_id,
            (await TargetUnionInfo.resolve_union("BINDC|X|1")).union_id,
            (await SenderUnionInfo.resolve_union("BINDD|1")).union_id,
            (await TargetUnionInfo.resolve_union("BINDD|X|1")).union_id,
        )
        return before == after

    except Exception:
        return False


@func_case
async def test_bind_start(tester: Tester):
    """akaribot.modules.core.common_tools.bind 的 bind start 测试"""
    await tester.test(_test_private_binds_both_unions, "私聊同时绑定 2 组测试")
    await tester.test(_test_cancel_leaves_nothing_bound, "取消后不残留部分绑定状态测试")

    return tester
