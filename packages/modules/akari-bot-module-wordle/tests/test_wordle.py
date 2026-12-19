"""wordle 模块集成测试，验证游戏完整流程与停止命令。"""

from akaribot.testing import All, Any, HasI18N, Tester, func_case


@func_case
async def test_wordle(tester: Tester):
    """wordle 模块测试，验证 Wordle 游戏完整流程。"""
    await tester.integrate(
        ["~wordle", "crane", "audio", "light", "moist", "plant", "blame"],
        All(
            HasI18N("wordle.message.start"),
            Any(HasI18N("wordle.message.finish"), HasI18N("wordle.message.finish.success")),
        ),
        "wordle 完整游戏流程",
    )
    return tester


@func_case
async def test_wordle_stop(tester: Tester):
    """wordle stop 测试，验证停止未开始的游戏。"""
    await tester.integrate("~wordle stop", HasI18N("game.message.stop.none"), "wordle stop 应提示游戏状态")
    return tester
