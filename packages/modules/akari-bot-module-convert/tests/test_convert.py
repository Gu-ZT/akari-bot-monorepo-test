"""convert 模块集成测试，验证单位转换。"""

from akaribot.testing import Contains, Tester, func_case


@func_case
async def test_convert(tester: Tester):
    """convert 模块测试，验证单位转换。"""
    await tester.integrate("~convert 100km mi", Contains("mi"), "convert 应输出目标单位")

    return tester
