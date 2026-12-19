"""akaribot.modules.core 管理员与模块授权命令集成测试。"""

from unittest.mock import AsyncMock, patch

from akaribot.core.i18n import Locale
from akaribot.testing import (
    ActionContains,
    All,
    Contains,
    HasI18N,
    Not,
    Tester,
    func_case,
)
from akaribot.testing.mock.session import MockMessageSession


def _strict_confirm_token(user: str, module: str) -> str:
    return Locale("zh_cn").t("core.message.auth.add.confirm.token", user=user, module=module)


async def _is_native_admin(user_id=None):
    # 将待查询成员统一视为平台原生管理员。
    return user_id is not None


@func_case
async def test_admin_list(tester: Tester):
    """admin list 命令测试。"""
    await tester.integrate("~admin list", HasI18N("core.message.admin.list.none"), "admin list 应显示管理员信息")
    return tester


@func_case
async def test_admin_add_remove(tester: Tester):
    """admin add 与 remove 流程测试。"""
    await tester.integrate(
        "~admin add TEST|999",
        HasI18N("core.message.admin.add.success", sender="TEST|999"),
        "admin add 应提示添加结果",
    )
    await tester.integrate(
        "~admin list",
        HasI18N("core.message.admin.list") & Contains("999"),
        "admin list 应包含新管理员",
    )
    await tester.integrate(
        "~admin remove TEST|999",
        HasI18N("core.message.admin.remove.success", sender="TEST|999"),
        "admin remove 应提示移除结果",
    )
    return tester


@func_case
async def test_admin_native_admin(tester: Tester):
    """admin add 与 remove 处理平台原生管理员测试。"""
    native = AsyncMock(side_effect=_is_native_admin)
    with patch.object(MockMessageSession, "check_native_permission", new=native):
        await tester.integrate(
            "~admin add TEST|999",
            HasI18N("core.message.admin.add.native"),
            "目标为平台原生管理员时应提示无需设置",
        )
        await tester.integrate(
            "~admin remove TEST|999",
            HasI18N("core.message.admin.remove.native"),
            "目标为平台原生管理员时应提示无法解除",
        )
    return tester


@func_case
async def test_auth_add_strict_confirmation(tester: Tester):
    """auth add 高危操作的严格确认流程测试。"""
    confirm_token = _strict_confirm_token("TEST|999", "auth")
    # 测试进程不包含平台节点，ID 所属范围校验由模拟对象提供。
    with patch("akaribot.modules.core.su_tools.auth.Alive.determine_sender_from", return_value="TEST"):
        await tester.integrate(
            ["~auth add TEST|999 auth", "是", confirm_token],
            All(
                HasI18N("core.message.auth.add.success", user="TEST|999", module="auth"),
                ActionContains(confirm_token),
            ),
            "auth add 应展示确认语句并提示授权结果",
        )
        await tester.integrate(
            "~auth list TEST|999",
            HasI18N("core.message.auth.list.entry", user="TEST|999", module="auth"),
            "auth list 应包含新授权",
        )
        await tester.integrate(
            ["~auth remove TEST|999 auth"],
            HasI18N("core.message.auth.remove.success", user="TEST|999", module="auth"),
            "auth remove 应提示取消结果",
        )
    return tester


@func_case
async def test_auth_add_rejects_wrong_confirmation(tester: Tester):
    """auth add 未原样回复确认口令时拒绝授权测试。"""
    confirm_token = _strict_confirm_token("TEST|998", "auth")
    with patch("akaribot.modules.core.su_tools.auth.Alive.determine_sender_from", return_value="TEST"):
        await tester.integrate(
            ["~auth add TEST|998 auth", "是", "确认"],
            All(
                ActionContains(confirm_token),
                Not(HasI18N("core.message.auth.add.success")),
            ),
            "确认语句不符时应展示确认语句并拒绝授权",
        )
        await tester.integrate(
            "~auth list TEST|998",
            HasI18N("core.message.auth.list.empty"),
            "auth list 应提示当前无授权记录",
        )
    return tester
