"""消息链原地修改的规范化单元测试。

`MessageChain.values` 的元素类型为 `MessageElement`。`append`、`+=` 等原地修改方法必须与 `assign()` 保持一致，
将纯字符串规范化为 `PlainElement` 并过滤空值，确保消息链在传递给 JobQueue 与 cattrs 序列化时结构有效。
"""

from akaribot.core.builtins.converter import converter
from akaribot.core.builtins.message.chain import MessageChain, MessageNodes
from akaribot.core.builtins.message.elements import PlainElement
from akaribot.core.builtins.message.internal import Plain
from akaribot.core.logger import Logger
from akaribot.testing import func_case, Tester


async def _test_append_normalizes_str():
    try:
        chain = MessageChain.create()
        chain.append("裸字符串")
        if len(chain.values) != 1 or not isinstance(chain.values[0], PlainElement):
            Logger.error(f"append should normalise str, got: {chain.values!r}")
            return False
        return chain.values[0].text == "裸字符串"

    except Exception:
        return False


async def _test_appended_chain_is_serialisable():
    # `finish()` 接收 `MessageChain` 时，`get_message_chain()` 直接返回原对象，绕过 `assign()` 规范化，
    # 因此原地 `append` 后的消息链必须可直接由 cattrs 序列化。
    try:
        chain = MessageChain.create()
        chain.append("裸字符串")
        converter.unstructure(chain, MessageChain | MessageNodes)
        return True

    except Exception:
        Logger.exception()
        return False


async def _test_iadd_list_normalizes_str():
    try:
        chain = MessageChain.create()
        chain += [Plain("甲"), "乙"]
        return len(chain.values) == 2 and all(isinstance(v, PlainElement) for v in chain.values)

    except Exception:
        return False


async def _test_append_skips_empty_and_none():
    try:
        chain = MessageChain.create()
        chain.append("")
        chain.append(None)
        return len(chain.values) == 0

    except Exception:
        return False


@func_case
async def test_chain_normalize(tester: Tester):
    """消息链原地修改的规范化测试"""
    await tester.test(_test_append_normalizes_str, "append 规范化字符串测试")
    await tester.test(_test_appended_chain_is_serialisable, "append 后可序列化测试")
    await tester.test(_test_iadd_list_normalizes_str, "+= 列表规范化测试")
    await tester.test(_test_append_skips_empty_and_none, "空值跳过测试")

    return tester
