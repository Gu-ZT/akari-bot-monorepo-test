"""core.builtins.session.internal 的 send_direct_message 消息规范化单元测试（依赖数据库）。"""

from datetime import UTC, datetime, timedelta

from akaribot.core.alive import Alive
from akaribot.core.builtins.converter import converter
from akaribot.core.builtins.message.chain import MessageChain, MessageNodes
from akaribot.core.builtins.message.internal import I18NContext, Plain
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.core.builtins.session.internal import MessageSession
from akaribot.core.database.models import JobQueuePeersTable, JobQueuesTable
from akaribot.core.queue.contracts import PlatformAPI
from akaribot.testing import func_case, Tester


async def _session(client: str) -> MessageSession:
    session_info = await SessionInfo.assign(
        target_id=f"{client}|Group|1",
        target_from=f"{client}|Group",
        client_name=client,
        sender_id=f"{client}|1",
        create=True,
    )
    return MessageSession(session_info=session_info)


async def _queued_message(client: str, message) -> dict:
    # 以给定输入参数调用 send_direct_message，返回其入队任务中的 message 字段。
    peer_id = f"TEST-PEER-{client}"
    metadata = {
        "target_prefix_list": [f"{client}|Group"],
        "sender_prefix_list": [client],
        "ctx_slot_index": 0,
    }
    lease_until = datetime.now(UTC) + timedelta(seconds=300)
    await JobQueuePeersTable.update_or_create(
        peer_id=peer_id,
        defaults={
            "role": "client",
            "service": client,
            "state": "ready",
            "capabilities": ["rpc", "signals"],
            "metadata": metadata,
            "heartbeat_at": datetime.now(UTC),
            "lease_until": lease_until,
        },
    )
    Alive.refresh_peer(peer_id, client, metadata=metadata, lease_until=lease_until)
    await JobQueuesTable.filter(action=PlatformAPI.send_message.name).delete()
    msg = await _session(client)
    await msg.send_direct_message(message)
    row = await JobQueuesTable.filter(action=PlatformAPI.send_message.name).first()
    return row.args["payload"]["message"] if row else {}


async def _test_bare_element_is_wrapped():
    # send_direct_message 必须对原始输入参数规范化后再入队。若直接传入独立元素，
    # 例如 `I18NContext(...)`，序列化后会缺少 values 字段，导致客户端反序列化为 MessageChain 或 MessageNodes 时抛出 KeyError。
    alive = Alive.values.copy()
    try:
        raw = await _queued_message("DIRECTA", I18NContext("message.success"))
        # 反序列化成功即验证入队内容已规范化为完整的 MessageChain。
        back = converter.structure(raw, MessageChain | MessageNodes)
        return raw.get("_type") == "MessageChain" and isinstance(back, MessageChain)

    except Exception:
        return False
    finally:
        Alive.values.clear()
        Alive.values.update(alive)


async def _test_plain_and_str_round_trip():
    alive = Alive.values.copy()
    try:
        for message in (Plain("hello"), "world"):
            raw = await _queued_message("DIRECTB", message)
            converter.structure(raw, MessageChain | MessageNodes)
            if raw.get("_type") != "MessageChain":
                return False
        return True

    except Exception:
        return False
    finally:
        Alive.values.clear()
        Alive.values.update(alive)


@func_case
async def test_send_direct_message(tester: Tester):
    """core.builtins.session.internal 的 send_direct_message 规范化测试"""
    try:
        await tester.test(_test_bare_element_is_wrapped, "bare 元素包装测试")
        await tester.test(_test_plain_and_str_round_trip, "Plain 与字符串往返测试")
    finally:
        await JobQueuePeersTable.filter(peer_id__startswith="TEST-PEER-DIRECT").delete()

    return tester
