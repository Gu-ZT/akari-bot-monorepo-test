"""hitokoto 模块集成测试，验证一言查询。"""

from akaribot.testing import Contains, Tester, func_case


@func_case
async def test_hitokoto(tester: Tester):
    """hitokoto 模块测试。"""
    await tester.integrate("~hitokoto", Contains("hitokoto.cn"), "hitokoto 应包含来源链接")

    return tester
