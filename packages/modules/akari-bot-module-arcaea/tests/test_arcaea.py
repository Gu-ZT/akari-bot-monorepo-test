"""arcaea 模块集成测试，验证 Arcaea 查询。"""

from akaribot.testing import HasI18N, Tester, func_case


@func_case
async def test_arcaea(tester: Tester):
    """arcaea 模块测试，验证 Arcaea 查询。"""
    await tester.integrate(
        "~arcaea download",
        HasI18N("arcaea.message.download", version=bool, url=bool),
        "arcaea download 应显示版本号",
    )
    return tester
