"""tweet 模块集成测试，验证不存在推文的处理。"""

from akaribot.testing import HasI18N, Tester, func_case


@func_case
async def test_tweet_not_found(tester: Tester):
    """tweet 模块测试，验证不存在的推文处理。"""
    await tester.integrate("~tweet 1", HasI18N("tweet.message.not_found"), "tweet 查询不存在的推文时应返回提示")
    return tester
