"""BotState 序列化与权限查询单元测试。"""

from akaribot.core.builtins.session.bot_state import BotState
from akaribot.core.queue import codec
from akaribot.testing import Tester, func_case


def _test_bot_state_is_serializable_and_preserves_unknown_permissions() -> bool:
    state = BotState(
        available=True,
        joined=True,
        permissions={"role": "admin", "bitset": 4, "custom": None},
        raw={"platform_field": ["value"]},
    )
    restored = codec.decode(codec.encode(state, BotState), BotState)
    return (
        restored == state
        and restored.has_permission("custom") is None
        and restored.has_permission("missing") is None
        and restored.has_permission("role") is None
    )


@func_case
async def test_bot_state(tester: Tester):
    """BotState 序列化与未知权限测试。"""
    await tester.test(_test_bot_state_is_serializable_and_preserves_unknown_permissions, "BotState 序列化与未知权限")
    return tester
