"""bugtracker 查询结果与版本字段单元测试。"""

from unittest.mock import AsyncMock, patch

from akaribot.core.builtins.message.elements import I18NContextElement
from akaribot.core.builtins.session.features import Features
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.core.builtins.session.internal import MessageSession
from akaribot.core.i18n import Locale
from akaribot.testing import func_case, Tester
from akaribot.modules.bugtracker.bugtracker import bugtracker_get

EMPTY_RESULT = '{"issues": []}'
FOUND_RESULT = """{"issues": [{"key": "MC-1", "fields": {"summary": "Test issue",
    "issuetype": {"name": "Bug"}, "status": {"name": "Open"}, "project": {"name": "Minecraft"}}}]}"""
# 未关联版本的漏洞中 versions 键存在但值为空列表，此处以 MC-310702 为例构造测试数据。
EMPTY_VERSIONS_RESULT = """{"issues": [{"key": "MC-310702", "fields": {"summary": "No version issue",
    "issuetype": {"name": "Bug"}, "status": {"name": "Open"}, "project": {"name": "Minecraft"},
    "versions": [], "fixVersions": []}}]}"""
# 单一版本与跨版本区间，用以覆盖 2 种文案分支。
ONE_VERSION_RESULT = """{"issues": [{"key": "MC-2", "fields": {"summary": "One version",
    "issuetype": {"name": "Bug"}, "status": {"name": "Open"}, "project": {"name": "Minecraft"},
    "versions": [{"name": "1.21"}]}}]}"""
MULTI_VERSION_RESULT = """{"issues": [{"key": "MC-3", "fields": {"summary": "Many versions",
    "issuetype": {"name": "Bug"}, "status": {"name": "Open"}, "project": {"name": "Minecraft"},
    "versions": [{"name": "1.20"}, {"name": "1.21"}]}}]}"""


async def _build_session(lang: str = "zh_cn") -> MessageSession:
    session_info = await SessionInfo.assign(
        target_id="TEST|Group|bugtracker",
        target_from="TEST|Group",
        client_name="TEST",
        sender_id="TEST|1",
        features=Features(),
    )
    session_info.locale = Locale(lang)
    return MessageSession(session_info=session_info)


async def _query(response: str, mojira_id: str, lang: str = "zh_cn"):
    msg = await _build_session(lang)
    with (
        patch("akaribot.modules.bugtracker.bugtracker.post_url", new=AsyncMock(return_value=response)),
        patch("akaribot.modules.bugtracker.bugtracker.get_url", new=AsyncMock(return_value="{}")),
    ):
        return await bugtracker_get(msg, mojira_id)


async def _test_empty_result_returns_prompt():
    result, link = await _query(EMPTY_RESULT, "MCBE-1")
    return isinstance(result, I18NContextElement) and result.key == "bugtracker.message.get_failed" and link is None


async def _test_found_result_still_parsed():
    result, link = await _query(FOUND_RESULT, "MC-1")
    text = str(result)
    return "[MC-1]" in text and "Test issue" in text and link == "https://bugs.mojang.com/browse/MC/issues/MC-1"


async def _test_empty_versions_does_not_raise():
    # versions 键存在但值为空列表时，bugtracker_get 应跳过版本文案拼接，避免读取首尾元素时抛出 IndexError。
    result, link = await _query(EMPTY_VERSIONS_RESULT, "MC-310702")
    text = str(result)
    return "MC-310702" in text and "版本" not in text and "Version" not in text


async def _test_single_version_rendered():
    zh_result, _ = await _query(ONE_VERSION_RESULT, "MC-2", lang="zh_cn")
    en_result, _ = await _query(ONE_VERSION_RESULT, "MC-2", lang="en_us")
    return "版本：1.21" in str(zh_result) and "Version: 1.21" in str(en_result)


async def _test_version_range_rendered():
    zh_result, _ = await _query(MULTI_VERSION_RESULT, "MC-3", lang="zh_cn")
    en_result, _ = await _query(MULTI_VERSION_RESULT, "MC-3", lang="en_us")
    return "版本：1.20 至 1.21" in str(zh_result) and "Versions: 1.20 – 1.21" in str(en_result)


@func_case
async def test_bugtracker_empty_result(tester: Tester):
    """bugtracker 查询结果与版本字段处理测试。"""
    await tester.test(_test_empty_result_returns_prompt, "空查询结果返回失败提示")
    await tester.test(_test_found_result_still_parsed, "非空查询结果正常解析并生成链接")
    await tester.test(_test_empty_versions_does_not_raise, "空版本列表跳过版本字段输出")
    await tester.test(_test_single_version_rendered, "单一版本按单版本格式输出")
    await tester.test(_test_version_range_rendered, "多个版本按版本区间格式输出")
    return tester
