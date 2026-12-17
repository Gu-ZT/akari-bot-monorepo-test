"""上报场景展开单元测试（需要数据库）。

`report_targets` 配置的是场景组，上报必须发送至该组下的全部平台场景。同一现实场景的多个
平台入口由 `pick_channel_heads` 合并为一条并互为备用，配置项指向的客户端离线时仍有备用会话可切换。

配置值不得直接视为平台场景 ID 获取会话，否则组内其余成员不参与时 `next_hops` 恒为空，
该客户端离线后整条上报会静默丢失。

组内展开与退役场景过滤统一集中在 `fetch_union_target_list` 中，按场景组推送的
`send_direct_message_to_union_target` 也通过该方法处理，其行为由 `test_union_push.py` 覆盖。
"""

from datetime import UTC, datetime, timedelta

from akaribot.core.alive import Alive
from akaribot.core.builtins.bot import Bot
from akaribot.core.database.models import JobQueuePeersTable, TargetUnionBind, TargetUnionInfo
from akaribot.testing import func_case, Tester

_CLIENT = "REPORTTEST"


async def _register_client():
    # 获取会话时需要由在线客户端缓存反向查找场景所属的客户端，未注册的客户端无法获取会话。
    # 缓存非空时 `Alive.determine_client(None)` 会直接抛出异常，而 `fetch_target` 会静默忽略，
    # 表现为静默缺少部分会话。
    metadata = {
        "target_prefix_list": [f"{_CLIENT}|Group"],
        "sender_prefix_list": [_CLIENT],
    }
    lease_until = datetime.now(UTC) + timedelta(seconds=300)
    await JobQueuePeersTable.update_or_create(
        peer_id="TEST-PEER-REPORT",
        defaults={
            "role": "client",
            "service": _CLIENT,
            "state": "ready",
            "capabilities": ["rpc", "signals"],
            "metadata": metadata,
            "heartbeat_at": datetime.now(UTC),
            "lease_until": lease_until,
        },
    )
    Alive.refresh_peer(
        "TEST-PEER-REPORT",
        _CLIENT,
        metadata=metadata,
        lease_until=lease_until,
    )


async def _test_resolves_platform_id_to_union():
    union = await TargetUnionInfo.resolve_union("REPORTTEST|Group|resolve_a")
    return await Bot.resolve_union_targets(["REPORTTEST|Group|resolve_a"]) == [union.union_id]


async def _test_union_id_leaves_no_stray_bind():
    union = await TargetUnionInfo.resolve_union("REPORTTEST|Group|stray")
    await Bot.resolve_union_targets([union.union_id])
    return not await TargetUnionBind.exists(target_id=union.union_id)


async def _test_unbound_target_dropped():
    return await Bot.resolve_union_targets(["REPORTTEST|Group|unbound"]) == []


async def _test_deduplicates_same_union():
    union = await TargetUnionInfo.resolve_union("REPORTTEST|Group|dedup_a")
    await union.bind_id("REPORTTEST|Group|dedup_b")

    resolved = await Bot.resolve_union_targets(["REPORTTEST|Group|dedup_a", "REPORTTEST|Group|dedup_b"])
    return resolved == [union.union_id]


async def _test_fetch_covers_all_union_members():
    await _register_client()
    union = await TargetUnionInfo.resolve_union("REPORTTEST|Group|fetch_a")
    await union.bind_id("REPORTTEST|Group|fetch_b")

    fetched = await Bot.fetch_union_target_list(["REPORTTEST|Group|fetch_a"])
    return {x.target_id for x in fetched} == {"REPORTTEST|Group|fetch_a", "REPORTTEST|Group|fetch_b"}


async def _test_fetch_accepts_single_value():
    await _register_client()
    union = await TargetUnionInfo.resolve_union("REPORTTEST|Group|single")
    fetched = await Bot.fetch_union_target_list(union.union_id)
    return [x.target_id for x in fetched] == ["REPORTTEST|Group|single"]


@func_case
async def test_report_targets(tester: Tester):
    """core 模块上报场景按场景组展开测试"""
    alive = Alive.values.copy()
    try:
        await tester.test(_test_resolves_platform_id_to_union, "平台场景 ID 归一为场景组")
        await tester.test(_test_union_id_leaves_no_stray_bind, "归一组 ID 不留脏映射行")
        await tester.test(_test_unbound_target_dropped, "未绑定目标略去")
        await tester.test(_test_deduplicates_same_union, "同组配置值去重")
        await tester.test(_test_fetch_covers_all_union_members, "取会话覆盖组内成员")
        await tester.test(_test_fetch_accepts_single_value, "接受单个场景 ID")
    finally:
        await JobQueuePeersTable.filter(peer_id="TEST-PEER-REPORT").delete()
        Alive.values.clear()
        Alive.values.update(alive)
    return tester
