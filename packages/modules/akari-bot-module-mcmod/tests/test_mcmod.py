"""mcmod 模块集成测试，验证 MCMOD 模组查询。"""

from akaribot.testing import Contains, Tester, func_case


@func_case
async def test_mcmod(tester: Tester):
    """mcmod 模块测试，验证 MCMOD 模组查询。"""
    await tester.integrate("~mcmod 创建", Contains("Minecraft"), "mcmod 搜索应返回模组信息")
    return tester
