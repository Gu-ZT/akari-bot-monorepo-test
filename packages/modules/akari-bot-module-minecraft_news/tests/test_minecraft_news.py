"""minecraft_news 模块定时任务集成测试。"""

from datetime import UTC, datetime, timedelta

from akaribot.core.alive import Alive
from akaribot.core.database.models import JobQueuePeersTable, JobQueuesTable
from akaribot.core.loader import ModulesManager
from akaribot.core.queue.contracts import PlatformAPI
from akaribot.testing import Tester, func_case
from akaribot.testing.mock.factory import TestDataFactory
from akaribot.testing.mock.scheduler import force_run_schedule, strict_http

SUBSCRIBER_TARGET = "TEST|Group|sched"
RSS_MODULES = ("minecraft-news", "feedback-news")


def _test_rss_modules_registered_as_schedule_only():
    modules = ModulesManager.return_modules_list()
    for name in RSS_MODULES:
        module = modules.get(name)
        if module is None or not module.rss:
            return False
        if len(module.schedule_list.set) == 0 or len(module.command_list.set) != 0:
            return False
    return True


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


async def _test_minecraft_news_posts_articles():
    results = await _run("minecraft-news", "akaribot.modules.minecraft_news", ("mcnews",))
    return _no_error(results) and await _posted_count() >= 1


async def _test_minecraft_news_deduplicates():
    await _run("minecraft-news", "akaribot.modules.minecraft_news", ("mcnews",))
    await _reset_queue()
    with strict_http():
        results = await force_run_schedule("minecraft-news", "akaribot.modules.minecraft_news", (), timeout=25)
    return _no_error(results) and await _posted_count() == 0


async def _test_feedback_news_posts_articles():
    results = await _run("feedback-news", "akaribot.modules.minecraft_news", ("mcfeedbacknews",))
    return _no_error(results) and await _posted_count() >= 1


@func_case
async def test_minecraft_news_schedules(tester: Tester):
    """minecraft_news 与 feedback_news 定时任务手动触发测试。"""
    alive = Alive.values.copy()
    try:
        await tester.test(_test_rss_modules_registered_as_schedule_only, "RSS 模块注册结构测试")
        await tester.test(_test_minecraft_news_posts_articles, "minecraft_news 推送文章测试")
        await tester.test(_test_minecraft_news_deduplicates, "minecraft_news 去重测试")
        await tester.test(_test_feedback_news_posts_articles, "feedback_news 推送文章测试")
    finally:
        Alive.values.clear()
        Alive.values.update(alive)
        await _reset_queue()
        await JobQueuePeersTable.filter(peer_id="TEST-PEER-SCHEDULED").delete()

    return tester
