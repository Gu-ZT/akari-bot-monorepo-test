"""core.builtins.session 私聊场景标识单元测试（依赖数据库）。"""

from akaribot.core.builtins.converter import converter
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.testing import func_case, Tester


async def _test_is_private_survives_serialization():
    try:
        # 会话由 bot 进程构造并通过队列投递至 Server 进程，标识在序列化前后需要保持完整。
        session_info = await SessionInfo.assign(
            target_id="PRIV|Private|1",
            target_from="PRIV|Private",
            client_name="PRIV",
            is_private=True,
            create=True,
        )
        raw = converter.unstructure(session_info)
        return raw.get("is_private") is True and converter.structure(raw, SessionInfo).is_private is True

    except Exception:
        return False


@func_case
async def test_session_private(tester: Tester):
    """core.builtins.session.info 私聊标识测试"""
    await tester.test(_test_is_private_survives_serialization, "跨进程传递测试")

    return tester
