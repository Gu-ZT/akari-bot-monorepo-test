"""mcv_rss 模块定时任务集成测试。"""

from datetime import UTC, datetime, timedelta

from akaribot.core.alive import Alive
from akaribot.core.database.models import JobQueuePeersTable, JobQueuesTable
from akaribot.core.queue.contracts import PlatformAPI
from akaribot.testing import Tester, func_case
from akaribot.testing.mock.factory import TestDataFactory
from akaribot.testing.mock.scheduler import force_run_schedule, strict_http

SUBSCRIBER_TARGET = "TEST|Group|sched"


async def _subscribe(module_name: str):
    await TestDataFactory.ensure_target(SUBSCRIBER_TARGET, modules=[module_name])
    metadata = {
        "target_prefix_list": ["TEST|Group"],
        "sender_prefix_list": ["TEST"],
    }
    lease_until = datetime.now(UTC) + timedelta(seconds=300)
    await JobQueuePeersTable.update_or_create(
        peer_id="TEST-PEER-SCHEDULED",
        defaults={
            "role": "client",
            "service": "TEST",
            "state": "ready",
            "capabilities": ["rpc", "signals"],
            "metadata": metadata,
            "heartbeat_at": datetime.now(UTC),
            "lease_until": lease_until,
        },
    )
    Alive.refresh_peer("TEST-PEER-SCHEDULED", "TEST", metadata=metadata, lease_until=lease_until)


async def _posted_count() -> int:
    return await JobQueuesTable.filter(action=PlatformAPI.post_message.name).count()


async def _reset_queue():
    await JobQueuesTable.all().delete()


async def _run(module_name: str, module_path: str | None = None, stored_keys: tuple[str, ...] = ()) -> list[dict]:
    await _reset_queue()
    await _subscribe(module_name)
    with strict_http():
        return await force_run_schedule(module_name, module_path, stored_keys, timeout=25)


def _no_error(results: list[dict]) -> bool:
    return bool(results) and all(r["success"] for r in results)


async def _test_mcv_rss_posts_versions():
    results = await _run("mcv-rss", "akaribot.modules.mcv_rss", ("mcv_rss", "mcnews"))
    return _no_error(results) and await _posted_count() >= 2


@func_case
async def test_mcv_rss_schedules(tester: Tester):
    """mcv_rss 定时任务手动触发测试。"""
    alive = Alive.values.copy()
    try:
        await tester.test(_test_mcv_rss_posts_versions, "mcv_rss 推送版本测试")
    finally:
        Alive.values.clear()
        Alive.values.update(alive)
        await _reset_queue()
        await JobQueuePeersTable.filter(peer_id="TEST-PEER-SCHEDULED").delete()

    return tester
