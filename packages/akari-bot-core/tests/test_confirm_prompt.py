"""确认提示文案选择单元测试。

快速确认包含 3 条相互独立的途径，分别是随消息键盘发送的按钮、由机器人添加的表情回应以及 QQ 独有的戳一戳。

三者必须依据各自的能力标志分别判定。若全部受 `support_reaction` 限制，按钮分支便无法触发，因为 QQ 官方机器人的 `support_reaction` 为 `False`，而该平台支持按钮。

按钮不受 `quick_confirm` 控制，该配置仅控制表情回应的添加与戳一戳的响应。
按钮在 `akaribot/adapters/qqbot/context.py` 中仅检查 `wait_type`，该配置停用时仍正常发送。
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from akaribot.core.builtins.session.internal import MessageSession, confirm_prompt_key
from akaribot.core.queue.contracts import PlatformAPI
from akaribot.testing import func_case, Tester


def _session(support_button: bool = False, support_reaction: bool = False, client_name: str = "TEST"):
    return SimpleNamespace(
        support_button=support_button,
        support_reaction=support_reaction,
        client_name=client_name,
    )


def _test_button_wins_over_reaction():
    key = confirm_prompt_key(_session(support_button=True, support_reaction=True))
    return key == "message.wait.confirm.prompt.button"


def _test_qq_gets_poke_prompt():
    key = confirm_prompt_key(_session(support_reaction=True, client_name="QQ"))
    return key == "message.wait.confirm.prompt.qq"


def _test_other_reaction_client():
    key = confirm_prompt_key(_session(support_reaction=True, client_name="Discord"))
    return key == "message.wait.confirm.prompt.reaction"


def _test_no_quick_path():
    return confirm_prompt_key(_session()) == "message.wait.confirm.prompt"


def _test_quick_confirm_off_disables_reaction():
    with patch("akaribot.core.builtins.session.internal.quick_confirm", False):
        key = confirm_prompt_key(_session(support_reaction=True, client_name="QQ"))
    return key == "message.wait.confirm.prompt"


def _test_quick_confirm_off_keeps_button():
    with patch("akaribot.core.builtins.session.internal.quick_confirm", False):
        key = confirm_prompt_key(_session(support_button=True))
    return key == "message.wait.confirm.prompt.button"


async def _test_qq_instance_uses_face_ids():
    for platform in ("QQ", "QQBot"):
        session = _session(support_reaction=True, client_name=f"{platform}-alt")
        session.platform_name = platform
        fake = SimpleNamespace(session_info=session)
        with patch.object(PlatformAPI, "add_reaction", AsyncMock()) as add:
            await MessageSession._add_confirm_reaction(fake, ["123"])
        if [call.args[-1] for call in add.call_args_list] != ["11093", "10060"]:
            return False
        if platform == "QQ" and confirm_prompt_key(session) != "message.wait.confirm.prompt.qq":
            return False
    return True


@func_case
async def test_confirm_prompt(tester: Tester):
    """core 确认提示文案选择逻辑测试。"""
    await tester.test(_test_button_wins_over_reaction, "按钮优先于表情回应")
    await tester.test(_test_qq_gets_poke_prompt, "QQ 提示包含戳一戳")
    await tester.test(_test_other_reaction_client, "其余平台使用表情回应提示")
    await tester.test(_test_no_quick_path, "无快速途径时仅提示确认词")
    await tester.test(_test_quick_confirm_off_disables_reaction, "停用快速确认后隐藏表情回应提示")
    await tester.test(_test_quick_confirm_off_keeps_button, "停用快速确认保留按钮提示")
    await tester.test(_test_qq_instance_uses_face_ids, "QQ 后缀实例使用平台表情编号与确认提示")
    return tester
