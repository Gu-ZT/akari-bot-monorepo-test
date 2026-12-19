"""mcplayer 模块集成测试，验证 Minecraft 玩家查询。"""

from akaribot.testing import Contains, Tester, func_case


@func_case
async def test_mcplayer(tester: Tester):
    """mcplayer 模块测试，验证 Minecraft 玩家查询。"""
    await tester.integrate("~mcplayer Notch", Contains("Notch"), "mcplayer 应显示玩家名称")
    await tester.integrate(
        "~mcplayer 069a79f444e94726a5befca90e38aaf5", Contains("Notch"), "mcplayer 按 UUID 查询应显示玩家名称"
    )
    return tester
