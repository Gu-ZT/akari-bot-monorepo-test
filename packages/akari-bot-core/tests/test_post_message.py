"""core.builtins.bot 主动推送通道合并与离线避让单元测试（依赖数据库）。"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from akaribot.core.alive import Alive
from akaribot.core.builtins.bot import Bot
from akaribot.core.builtins.message.chain import MessageChain
from akaribot.core.builtins.session.info import FetchedSessionInfo
from akaribot.core.database.models import JobQueuePeersTable, JobQueuesTable, TargetUnionInfo, TargetUnionBind
from akaribot.core.queue.client import post_message, send_private_msg
from akaribot.core.queue.server import JobQueueServer
from akaribot.core.queue.contracts import PlatformAPI, ServerAPI
from akaribot.core.queue.errors import RpcUnavailableError
from akaribot.testing import func_case, Tester


async def _build_channel(prefix: str) -> list[FetchedSessionInfo]:
    # 构造一组“同一条消息通道、分属 2 个平台”的会话。
    union = await TargetUnionInfo.resolve_union(f"{prefix}1|Group|a")
    await union.bind_id(f"{prefix}2|Group|b")
    await TargetUnionBind.filter(union_id=union.union_id).update(channel_id=1)

    sessions = []
    for client in (f"{prefix}1", f"{prefix}2"):
        target_id = f"{client}|Group|{'a' if client.endswith('1') else 'b'}"
        sessions.append(
            await FetchedSessionInfo.assign(
                target_id=target_id, client_name=client, target_from=f"{client}|Group", fetch=True
            )
        )
    return sessions


async def _register_client(client: str) -> None:
    metadata = {
        "target_prefix_list": [f"{client}|Group"],
        "sender_prefix_list": [client],
    }
    lease_until = datetime.now(UTC) + timedelta(seconds=300)
    await JobQueuePeersTable.update_or_create(
        peer_id=f"TEST-PEER-{client}",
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
    Alive.refresh_peer(f"TEST-PEER-{client}", client, metadata=metadata, lease_until=lease_until)


async def _take_posted() -> list[tuple[str, list[str]]]:
    # 获取并清空已入队的主动推送任务，返回 `(目标会话, 备用会话列表)`。
    rows = await JobQueuesTable.filter(action=PlatformAPI.post_message.name)
    await JobQueuesTable.filter(action=PlatformAPI.post_message.name).delete()
    return [
        (r.args["payload"]["session_info"]["target_id"], r.args["payload"]["session_info"]["next_hops"]) for r in rows
    ]


async def _test_channel_posts_once_with_next_hops():
    alive = Alive.values.copy()
    try:
        sessions = await _build_channel("POSTA")
        Alive.values.clear()
        for client in ("POSTA1", "POSTA2"):
            await _register_client(client)

        await Bot.post_message("", MessageChain.assign("hello"), sessions)
        posted = await _take_posted()

        # 同一条通道对应同一现实场景，推送 2 次即发出 2 条重复消息。
        return posted == [("POSTA1|Group|a", ["POSTA2|Group|b"])]

    except Exception:
        return False
    finally:
        Alive.values.clear()
        Alive.values.update(alive)


async def _test_offline_client_skipped():
    alive = Alive.values.copy()
    try:
        sessions = await _build_channel("POSTB")
        Alive.values.clear()
        # 仅第二个平台在线时，队首应替换为该平台，备用会话列表随之清空。
        await _register_client("POSTB2")

        await Bot.post_message("", MessageChain.assign("hello"), sessions)
        return await _take_posted() == [("POSTB2|Group|b", [])]

    except Exception:
        return False
    finally:
        Alive.values.clear()
        Alive.values.update(alive)


async def _test_all_offline_posts_nothing():
    alive = Alive.values.copy()
    try:
        sessions = await _build_channel("POSTC")
        Alive.values.clear()

        await Bot.post_message("", MessageChain.assign("hello"), sessions)
        return await _take_posted() == []

    except Exception:
        return False
    finally:
        Alive.values.clear()
        Alive.values.update(alive)


async def _test_rpc_rejects_offline_client():
    alive = Alive.values.copy()
    try:
        Alive.values.clear()
        # 向离线客户端发起调用时必须立即抛出异常，避免创建无人处理的请求或结果等待对象。
        try:
            await JobQueueServer.call("POSTD", PlatformAPI.send_message.name, {})
        except RpcUnavailableError:
            return not await JobQueuesTable.filter(action=PlatformAPI.send_message.name).exists()
        return False

    except Exception:
        return False
    finally:
        Alive.values.clear()
        Alive.values.update(alive)


async def _test_muted_target_posts_nothing():
    alive = Alive.values.copy()
    try:
        sessions = await _build_channel("POSTG")
        Alive.values.clear()
        for client in ("POSTG1", "POSTG2"):
            await _register_client(client)

        union = await TargetUnionInfo.get_by_target_id("POSTG1|Group|a")
        union.muted = True
        await union.save()
        for session in sessions:
            await session.refresh_info()

        await Bot.post_message("", MessageChain.assign("hello"), sessions)
        return await _take_posted() == []

    except Exception:
        return False
    finally:
        Alive.values.clear()
        Alive.values.update(alive)


async def _test_muted_direct_message_skipped():
    union = await TargetUnionInfo.resolve_union("POSTH1|Group|a")
    union.muted = True
    await union.save()
    session = await FetchedSessionInfo.assign(
        target_id="POSTH1|Group|a", client_name="POSTH1", target_from="POSTH1|Group", fetch=True
    )
    submitted = AsyncMock()
    with patch.object(PlatformAPI, "send_message", new=SimpleNamespace(submit=submitted)):
        await Bot.send_direct_message(session, MessageChain.assign("hello"))
    return submitted.await_count == 0


async def _test_post_exception_uses_next_hop():
    session = SimpleNamespace(target_id="POSTE1|Group|a", next_hops=["POSTE2|Group|b"])
    context = SimpleNamespace(send_message=AsyncMock(side_effect=RuntimeError("platform failed")))
    next_hop = AsyncMock()
    message = MessageChain.assign("hello")
    with (
        patch("akaribot.core.queue.client.resolve_context", new=AsyncMock(return_value=context)),
        patch.object(ServerAPI.post_next_hop, "submit", new=next_hop),
    ):
        result = await post_message(session, message, "wiki")
    next_hop.assert_awaited_once_with(["POSTE2|Group|b"], message, "wiki")
    return result == []


async def _test_private_exception_returns_empty():
    session = SimpleNamespace(target_id="POSTF|Group|a")
    context = SimpleNamespace(send_private_msg=AsyncMock(side_effect=RuntimeError("platform failed")))
    message = MessageChain.assign("hello")
    with patch("akaribot.core.queue.client.resolve_context", new=AsyncMock(return_value=context)):
        result = await send_private_msg(session, "POSTF|user", message)
    return result == []


@func_case
async def test_post_message(tester: Tester):
    """core.builtins.bot 主动推送测试"""
    try:
        await tester.test(_test_channel_posts_once_with_next_hops, "同通道仅推送 1 次测试")
        await tester.test(_test_offline_client_skipped, "离线客户端跳过测试")
        await tester.test(_test_all_offline_posts_nothing, "全部离线放弃推送测试")
        await tester.test(_test_muted_target_posts_nothing, "机器人被禁止发言时，场景不接收主动推送")
        await tester.test(_test_muted_direct_message_skipped, "机器人被禁止发言时，直发消息被拦截")
        await tester.test(_test_rpc_rejects_offline_client, "离线时不入队测试")
        await tester.test(_test_post_exception_uses_next_hop, "平台异常时主动推送尝试备用会话测试")
        await tester.test(_test_private_exception_returns_empty, "平台异常时私聊返回空消息 ID 测试")
    finally:
        await JobQueuePeersTable.filter(peer_id__startswith="TEST-PEER-POST").delete()

    return tester
