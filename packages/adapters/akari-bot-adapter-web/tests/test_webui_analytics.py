"""akaribot.adapters.web.api 统计接口的时间窗口筛选单元测试（需要数据库）。"""

import inspect
from datetime import datetime, timedelta, UTC
from unittest.mock import patch

import akaribot.adapters.web.api.api as web_api
from akaribot.core.database.models import AnalyticsData
from akaribot.testing import func_case, Tester

MARKER = "webui_analytics_probe"


async def _add_record(hours_ago: float) -> None:
    record = await AnalyticsData.create(
        module_name=MARKER,
        module_type="command",
        target_id="WEBAPI|Group|1",
        sender_id="WEBAPI|1",
        command=f"~{MARKER}",
    )
    record.timestamp = datetime.now(UTC) - timedelta(hours=hours_ago)
    await record.save(update_fields=["timestamp"])


async def _test_analytics_counts_records_in_window():
    # 单元测试直接验证接口业务逻辑，跳过 SlowAPI 的 Request 类型与频率限制状态检查。
    # inspect.unwrap 可兼容装饰器层数变化，避免耦合固定数量的 __wrapped__ 属性。
    endpoint = inspect.unwrap(web_api.get_analytics)
    try:
        # 接口按整个数据库统计，同批测试可能已写入其他记录，因此以增量为准。
        with patch.object(web_api, "verify_jwt", lambda request: None):
            before = await endpoint(None, days=1)

            await _add_record(hours_ago=1)
            await _add_record(hours_ago=20)
            # 该记录超出 1 天的统计窗口，应排除在统计之外。
            await _add_record(hours_ago=30)

            after = await endpoint(None, days=1)

        return (
            after["count"] - before["count"] == 2
            and len(after["data"]) - len(before["data"]) == 2
            and sum(1 for row in after["data"] if row["module_name"] == MARKER) == 2
        )

    finally:
        await AnalyticsData.filter(module_name=MARKER).delete()


@func_case
async def test_webui_analytics_modules(tester: Tester):
    """akaribot.adapters.web.api 模块调用数量统计接口测试"""
    await tester.test(_test_analytics_modules_counts_in_window, "模块统计时间窗口测试")
    await tester.test(_test_analytics_modules_ranks_by_count, "模块统计排序与占比测试")

    return tester


async def _test_analytics_modules_counts_in_window():
    endpoint = inspect.unwrap(web_api.get_analytics_modules)
    try:
        with patch.object(web_api, "verify_jwt", lambda request: None):
            before = await endpoint(None, days=1)

            await _add_record(hours_ago=1)
            # 该记录超出 1 天的统计窗口，应排除在统计之外。
            await _add_record(hours_ago=30)

            after = await endpoint(None, days=1)

        records = {row["module_name"]: row for row in after["modules"]}
        marker = records.get(MARKER)
        return (
            after["count"] - before["count"] == 1
            and after["total_modules"] == len(after["modules"])
            and marker is not None
            and marker["count"] == 1
            and 0 < marker["percent"] <= 100
        )

    finally:
        await AnalyticsData.filter(module_name=MARKER).delete()


async def _test_analytics_modules_ranks_by_count():
    endpoint = inspect.unwrap(web_api.get_analytics_modules)
    try:
        await _add_record(hours_ago=1)
        await _add_record(hours_ago=2)
        with patch.object(web_api, "verify_jwt", lambda request: None):
            result = await endpoint(None, days=1)

        counts = [row["count"] for row in result["modules"]]
        marker = next(row for row in result["modules"] if row["module_name"] == MARKER)
        return (
            result["days"] == 1
            and result["total_modules"] == len(result["modules"])
            and counts == sorted(counts, reverse=True)
            and sum(counts) == result["count"]
            and marker["count"] == 2
            and 0 < marker["percent"] <= 100
        )

    finally:
        await AnalyticsData.filter(module_name=MARKER).delete()


@func_case
async def test_webui_analytics(tester: Tester):
    """akaribot.adapters.web.api 统计接口测试"""
    await tester.test(_test_analytics_counts_records_in_window, "统计接口时间窗口测试")

    return tester
