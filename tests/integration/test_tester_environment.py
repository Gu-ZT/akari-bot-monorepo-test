"""测试会话环境开关，验证平台、模块启用状态与权限判定。"""

from akaribot.testing import All, Contains, ContainsAll, Not, Tester, func_case


@func_case
async def test_default_environment(tester: Tester):
    """默认环境保留全部模块与超级用户身份。"""
    await tester.integrate("~coin", Contains("硬币"), "默认无需启用模块即可执行命令")
    await tester.integrate(
        "~wiki-audit query https://example.test/wiki/Page",
        Not(Contains("你没有使用该命令的权限")),
        "默认发送者为超级用户",
    )
    return tester


@func_case
async def test_environment_platform(tester: Tester):
    """指定 platform 时会话切换对应平台与可用模块集合。"""
    await tester.integrate(
        "~whoami",
        ContainsAll("QQ|0", "QQ|Group|0"),
        "会话 ID 应跟随指定平台",
        platform="QQ|Group",
    )
    return tester


@func_case
async def test_environment_require_enable(tester: Tester):
    """指定 require_enable 时按场景真实启用状态判定。"""
    await tester.integrate(
        ["~coin", "是"],
        All(Contains("未启用"), Contains("硬币")),
        "未启用模块应先提示启用，确认后再执行命令",
        require_enable=True,
    )
    await tester.integrate("~coin", Contains("硬币"), "启用后可直接执行命令", require_enable=True)
    return tester


@func_case
async def test_environment_superuser(tester: Tester):
    """指定 superuser=False 时拒绝受限命令。"""
    await tester.integrate(
        "~wiki-audit query https://example.test/wiki/Page",
        Contains("你没有使用该命令的权限"),
        "非超级用户不可使用受限模块",
        superuser=False,
    )
    return tester


@func_case
async def test_environment_admin(tester: Tester):
    """指定 admin=False 时拒绝管理员命令。"""
    await tester.integrate(
        "~admin list",
        Contains("仅限"),
        "非管理员不可使用管理员命令",
        superuser=False,
        admin=False,
    )
    await tester.integrate(
        "~admin list",
        Contains("管理员"),
        "超级用户仍可执行管理员命令",
        admin=False,
    )
    return tester
