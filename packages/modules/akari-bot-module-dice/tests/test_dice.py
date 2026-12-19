"""dice 模块集成测试，验证掷骰子命令与错误处理。"""

from akaribot.testing import All, Any, Contains, HasI18N, Tester, func_case


@func_case
async def test_dice(tester: Tester):
    """dice 模块测试。"""
    await tester.integrate(
        "~dice",
        All(HasI18N("dice.message.error"), HasI18N("dice.message.error.value.sides.invalid")),
        "dice 未提供参数时应提示无法解析",
    )
    await tester.integrate(
        "~dice 2d6", All(HasI18N("dice.message.output"), Contains("2d6")), "dice 2d6 应输出表达式与掷骰子结果"
    )
    await tester.integrate(
        "~dice d20", All(HasI18N("dice.message.output"), Contains("d20")), "dice d20 应输出表达式与掷骰子结果"
    )
    await tester.integrate(
        "~dice d20 10",
        All(
            HasI18N("dice.message.output"),
            Any(HasI18N("dice.message.dc.success"), HasI18N("dice.message.dc.fail")),
        ),
        "dice d20 10 应输出掷骰子结果",
    )
    await tester.integrate(
        "~dice 4d6k3", All(HasI18N("dice.message.output"), Contains("4d6k3")), "dice 4d6k3 应输出保留高位结果"
    )
    await tester.integrate(
        "~dice 4d6q3", All(HasI18N("dice.message.output"), Contains("4d6q3")), "dice 4d6q3 应输出保留低位结果"
    )
    await tester.integrate(
        "~dice 2d6+3", All(HasI18N("dice.message.output"), Contains("2d6+3")), "dice 2d6+3 应输出结果"
    )
    await tester.integrate("~dice invalid_xyz", HasI18N("dice.message.error"), "dice 无效表达式应提示错误")
    await tester.integrate(
        "~dice 4d6kh3", HasI18N("dice.message.error.syntax"), "dice 不支持的 kh 表达式应提示语法无效"
    )

    return tester
