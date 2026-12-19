"""akaribot.modules.core.su_tools.analytics 统计时间窗口时区处理单元测试（需要数据库）。"""

import warnings
from datetime import timedelta

from akaribot.core.database.models import AnalyticsData
from akaribot.testing import func_case, Tester
from akaribot.core.utils.timezone import core_midnight


async def _test_window_emits_no_naive_warning():
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            old = core_midnight()
            await AnalyticsData.get_count_by_times(old + timedelta(days=1), old)
        # 未携带时区信息的时间会被 Tortoise 视作 UTC，除了产生告警日志，还会导致统计窗口整体偏移一个时区差。
        return not [w for w in caught if "naive datetime" in str(w.message)]

    except Exception:
        return False


async def _test_window_counts_today_only():
    marker = "analytics_window_probe"
    try:
        old = core_midnight()
        new = old + timedelta(days=1)
        before = await AnalyticsData.get_count_by_times(new, old, marker)

        for offset in (timedelta(hours=1), timedelta(hours=12)):
            record = await AnalyticsData.create(
                module_name=marker, module_type="command", target_id="A|Group|1", command=f"~{marker}"
            )
            record.timestamp = old + offset
            await record.save(update_fields=["timestamp"])
        # 昨天与明天各构造 1 条记录，均排除在今日统计窗口之外。
        for offset in (timedelta(hours=-1), timedelta(days=1, hours=1)):
            record = await AnalyticsData.create(
                module_name=marker, module_type="command", target_id="A|Group|1", command=f"~{marker}"
            )
            record.timestamp = old + offset
            await record.save(update_fields=["timestamp"])

        return await AnalyticsData.get_count_by_times(new, old, marker) - before == 2

    except Exception:
        return False
    finally:
        await AnalyticsData.filter(module_name=marker).delete()


@func_case
async def test_analytics_window(tester: Tester):
    """akaribot.modules.core.su_tools.analytics 统计时间窗口测试"""
    await tester.test(_test_window_emits_no_naive_warning, "无 naive datetime 警告测试")
    await tester.test(_test_window_counts_today_only, "今日窗口边界测试")

    return tester
