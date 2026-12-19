"""idlist 模块集成测试，验证命令 ID 查询。"""

from akaribot.testing import Contains, HasI18N, Tester, func_case


@func_case
async def test_idlist(tester: Tester):
    """idlist 模块测试，验证命令 ID 查询。"""
    await tester.integrate("~idlist stone", Contains("stone"), "idlist 应返回匹配结果")
    await tester.integrate(
        "~idlist nonexistent_xyz_12345",
        HasI18N("idlist.message.none"),
        "idlist 查询不存在的条目时应提示未找到匹配结果",
    )

    return tester
