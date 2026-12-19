"""wiki 模块定时任务与 Hook 集成测试。"""

from datetime import UTC, datetime, timedelta

from akaribot.core.alive import Alive
from akaribot.core.database.models import JobQueuePeersTable, JobQueuesTable
from akaribot.core.queue.contracts import PlatformAPI
from akaribot.testing import Tester, func_case
from akaribot.testing.mock.factory import TestDataFactory
from akaribot.testing.mock.scheduler import (
    force_run_schedule,
    get_module_hooks,
    run_hook,
    strict_http,
)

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


async def _test_teahouse_weekly_posts():
    results = await _run("teahouse-weekly-rss")
    return _no_error(results) and await _posted_count() >= 1


async def _test_wikilog_keepalive_hook_runs():
    result = await run_hook("wikilog.keepalive")
    return result["success"]


async def _keepalive_failure_message_count(api: str) -> int:
    count = 0
    rows = await JobQueuesTable.filter(action=PlatformAPI.send_message.name).values("args")
    for row in rows:
        payload = (row.get("args") or {}).get("payload") or {}
        for value in (payload.get("message") or {}).get("values") or []:
            if (
                value.get("key") == "wikilog.message.keepalive.failed"
                and (value.get("kwargs") or {}).get("link") == api
            ):
                count += 1
    return count


async def _test_wikilog_keepalive_reports_failure_to_target():
    from akaribot.modules.wiki.database.models import WikiLogTargetSetInfo

    await _subscribe("wiki")
    records = await WikiLogTargetSetInfo.get_by_target_id(SUBSCRIBER_TARGET)
    api = "https://keepalive-unreachable.example/api.php"
    if not await records.conf_wiki(api, add=True):
        return False
    if not await records.set_keep_alive(api, True):
        return False
    try:
        await _reset_queue()
        with strict_http():
            result = await run_hook("wikilog.keepalive")
        return result["success"] and await _keepalive_failure_message_count(api) >= 1
    finally:
        await records.conf_wiki(api)


async def _test_wiki_autosearch_hook_returns_titles():
    from akaribot.core.builtins.session.info import SessionInfo
    from akaribot.modules.wiki.database.models import WikiTargetInfo

    await TestDataFactory.ensure_target(SUBSCRIBER_TARGET, modules=["wiki"])
    session = await SessionInfo.assign(
        target_id=SUBSCRIBER_TARGET,
        client_name="TEST",
        target_from="TEST|Group",
        sender_id="TEST|0",
        sender_from="TEST",
    )
    target = await WikiTargetInfo.get_by_target_id(SUBSCRIBER_TARGET)
    await target.add_start_wiki("https://zh.minecraft.wiki/api.php")

    with strict_http():
        result = await run_hook("wiki.autosearch", {"title": "Minecraft"}, session_info=session)
    return result["success"] and isinstance(result["result"], list) and len(result["result"]) > 0


async def _test_wiki_custom_iw_hook_returns_list():
    from akaribot.core.builtins.session.info import SessionInfo

    session = await SessionInfo.assign(
        target_id=SUBSCRIBER_TARGET,
        client_name="TEST",
        target_from="TEST|Group",
        sender_id="TEST|0",
        sender_from="TEST",
    )
    result = await run_hook("wiki.auto_get_custom_iw_list", session_info=session)
    return result["success"] and isinstance(result["result"], list)


async def _test_wiki_bot_login_hook_accepts_cookies():
    result = await run_hook("wiki-bot.login_wiki_bots", {"cookies": {"session": "test"}})
    return result["success"]


def _test_all_named_hooks_are_reachable():
    hooks = get_module_hooks()
    expected = {
        "wiki.autosearch",
        "wiki.auto_get_custom_iw_list",
        "wiki-bot.login_wiki_bots",
        "wikilog.keepalive",
    }
    return expected.issubset(set(hooks))


@func_case
async def test_teahouse_weekly_rss(tester: Tester):
    """teahouse_weekly_rss 定时任务手动触发测试。"""
    alive = Alive.values.copy()
    try:
        await tester.test(_test_teahouse_weekly_posts, "teahouse_weekly_rss 推送测试")
    finally:
        Alive.values.clear()
        Alive.values.update(alive)
        await _reset_queue()
        await JobQueuePeersTable.filter(peer_id="TEST-PEER-SCHEDULED").delete()

    return tester


@func_case
async def test_module_hooks(tester: Tester):
    """模块 Hook 手动触发测试。"""
    alive = Alive.values.copy()
    try:
        await tester.test(_test_all_named_hooks_are_reachable, "带名称的 Hook 均已注册测试")
        await tester.test(_test_wikilog_keepalive_hook_runs, "wikilog.keepalive 触发测试")
        await tester.test(_test_wikilog_keepalive_reports_failure_to_target, "wikilog.keepalive 失败时发送会话通知测试")
        await tester.test(_test_wiki_autosearch_hook_returns_titles, "wiki.autosearch 返回候选标题测试")
        await tester.test(_test_wiki_custom_iw_hook_returns_list, "wiki.auto_get_custom_iw_list 返回列表测试")
        await tester.test(_test_wiki_bot_login_hook_accepts_cookies, "wiki-bot.login_wiki_bots 触发测试")
    finally:
        Alive.values.clear()
        Alive.values.update(alive)
        await _reset_queue()
        await JobQueuePeersTable.filter(peer_id="TEST-PEER-SCHEDULED").delete()

    return tester
