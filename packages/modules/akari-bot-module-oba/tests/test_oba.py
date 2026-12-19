"""oba 模块集成测试，验证 OpenBMCLAPI 状态查询。"""

from akaribot.testing import HasI18N, Tester, func_case


@func_case
async def test_oba(tester: Tester):
    """oba 模块测试，验证 OpenBMCLAPI 状态。"""
    await tester.integrate("~oba status", HasI18N("oba.message.status.detail"), "oba status 应显示节点信息")
    return tester
