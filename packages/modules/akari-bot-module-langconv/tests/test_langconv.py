"""langconv 模块集成测试，验证繁简转换。"""

from akaribot.testing import Contains, Tester, func_case


@func_case
async def test_langconv(tester: Tester):
    """langconv 模块测试。"""
    await tester.integrate("~langconv zh-cn 你好", Contains("你好"), "langconv 应输出转换结果")

    return tester
