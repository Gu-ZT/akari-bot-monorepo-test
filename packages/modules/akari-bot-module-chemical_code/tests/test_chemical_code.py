"""chemical_code 模块集成测试，验证停止命令。"""

from akaribot.testing import HasI18N, Tester, func_case


@func_case
async def test_chemical_code_stop(tester: Tester):
    """chemical_code stop 测试，验证停止未开始的游戏。"""
    await tester.integrate(
        "~chemical_code stop", HasI18N("game.message.stop.none"), "chemical_code stop 应提示游戏状态"
    )
    return tester
