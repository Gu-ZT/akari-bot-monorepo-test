"""color 模块集成测试，验证颜色查询。"""

from akaribot.testing import ContainsAll, Tester, func_case


@func_case
async def test_color(tester: Tester):
    """color 模块测试，验证颜色查询。"""
    await tester.integrate("~color #FF0000", ContainsAll("HEX", "RGB"), "color 应输出 HEX 与 RGB 值")

    return tester
