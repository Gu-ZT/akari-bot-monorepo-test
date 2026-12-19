"""coin 模块集成测试，验证抛掷硬币命令与边界参数。"""

from akaribot.testing import Any, HasI18N, Tester, func_case


@func_case
async def test_coin(tester: Tester):
    """coin 模块测试。"""
    await tester.integrate("~coin", HasI18N("coin.message.single.prompt"), "coin 应输出硬币结果")
    await tester.integrate(
        "~coin 10",
        Any(HasI18N("coin.message.mix.prompt", count=10), HasI18N("coin.message.all.prompt", count=10)),
        "coin 10 应输出多枚硬币结果与数量",
    )
    await tester.integrate("~coin 0", HasI18N("coin.message.nocoin"), "coin 0 应提示空气")
    await tester.integrate("~coin -1", HasI18N("coin.message.invalid.amount"), "coin -1 应提示无效数量")

    return tester
