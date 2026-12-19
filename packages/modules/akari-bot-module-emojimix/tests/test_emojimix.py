"""emojimix 模块集成测试，验证 Emoji 混合。"""

from akaribot.core.builtins.message.elements import ImageElement
from akaribot.testing import Exist, Tester, func_case


@func_case
async def test_emojimix(tester: Tester):
    """emojimix 模块测试，验证 Emoji 混合。"""
    await tester.integrate("~emojimix", Exist(ImageElement), "emojimix 应输出图片")

    return tester
