"""nbnhhsh 模块集成测试，验证缩写翻译。"""

from akaribot.testing import Contains, HasI18N, Tester, func_case


@func_case
async def test_nbnhhsh(tester: Tester):
    """nbnhhsh 模块测试，验证缩写翻译。"""
    await tester.integrate("~nbnhhsh yyds", Contains("永远滴神"), "nbnhhsh 应返回缩写含义")
    await tester.integrate(
        "~nbnhhsh abcdefghijk_xyz",
        Contains("A boy can do everything for girl"),
        "nbnhhsh 应返回首段缩写的含义",
    )
    await tester.integrate(
        "~nbnhhsh zzz_no_such_abbr",
        HasI18N("nbnhhsh.message.not_found"),
        "nbnhhsh 查询无结果时应提示未找到缩写",
    )

    return tester
