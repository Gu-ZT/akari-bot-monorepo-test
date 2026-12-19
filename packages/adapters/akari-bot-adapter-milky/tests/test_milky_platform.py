"""Milky 适配器权限组与导入隔离单元测试。"""

import subprocess
import sys
from unittest.mock import AsyncMock, patch

import akaribot.adapters.milky.context as milky_context
from akaribot.adapters.milky.context import MilkyContextManager
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.testing import Tester, func_case

_FORBIDDEN_CHAT_ADAPTER_MODULES = (
    "akaribot.core.utils.web_render",
    "akaribot.core.queue.server",
    "playwright",
    "tortoise",
    "asyncmy",
)


def _run_isolated_import_guard(script: str, forbidden: tuple[str, ...]) -> bool:
    check_script = (
        "import sys\n"
        f"{script}\n"
        f"forbidden = {forbidden!r}\n"
        "loaded = [\n"
        "    prefix for prefix in forbidden\n"
        "    if any(name == prefix or name.startswith(prefix + '.') for name in sys.modules)\n"
        "]\n"
        "assert not loaded, f'unexpected modules loaded: {loaded}'\n"
    )
    probe = subprocess.run(
        [sys.executable, "-c", check_script],
        capture_output=True,
        timeout=30,
        check=False,
    )
    return probe.returncode == 0


async def _test_milky_permission_groups():
    set_admin = AsyncMock(return_value=None)
    session = SessionInfo(
        target_id="QQ|Group|123",
        target_from="QQ|Group",
        sender_id="QQ|1",
        sender_from="QQ",
        client_name="QQ",
        session_id="milky-permission-groups",
    )

    with patch.object(milky_context.milky_bot, "set_group_member_admin", new=set_admin):
        await MilkyContextManager.grant_permission_group(session, ["QQ|1", "QQ|2"], ["admin"])
        await MilkyContextManager.revoke_permission_group(session, "QQ|1", "admin")
        await MilkyContextManager.grant_permission_group(session, "QQ|1", "role|10")

    calls = set_admin.await_args_list
    return [item.kwargs for item in calls] == [
        {"group_id": 123, "user_id": 1, "is_set": True},
        {"group_id": 123, "user_id": 2, "is_set": True},
        {"group_id": 123, "user_id": 1, "is_set": False},
    ]


def _test_milky_imports_skip_orm_modules() -> bool:
    script = (
        "from unittest.mock import patch\n"
        "from akaribot.adapters.milky.config import MilkyConfig\n"
        "with patch.object(MilkyConfig, 'enable', False, create=True):\n"
        "    import akaribot.adapters.milky.bot\n"
    )
    return _run_isolated_import_guard(script, _FORBIDDEN_CHAT_ADAPTER_MODULES)


@func_case
async def test_milky_platform(tester: Tester):
    """Milky 适配器权限组与导入隔离测试。"""
    await tester.test(_test_milky_permission_groups, "Milky 权限组授予与移除测试")
    await tester.test(_test_milky_imports_skip_orm_modules, "Milky 适配器导入隔离 ORM 与重型模块")
    return tester
