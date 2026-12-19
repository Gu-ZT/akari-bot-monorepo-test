"""直接验证匹配器的正反例。命令执行由集成测试用例覆盖。"""

from akaribot.core.builtins.message.chain import MessageChain, MessageNodes
from akaribot.core.builtins.message.elements import (
    ActionTextElement,
    CardElement,
    EmbedElement,
    EmbedFieldElement,
    I18NContextElement,
    MarkdownElement,
    PlainElement,
)
from akaribot.testing import (
    All,
    Any,
    AnyOutput,
    Contains,
    Empty,
    HasI18N,
    Length,
    Match,
    NoException,
    Not,
    Predicate,
    Regex,
    StartsWith,
    EndsWith,
    Tester,
    func_case,
)
from akaribot.testing.mock.session import I18NRecord, collect_i18n_records


def _output(text):
    return {"output": [PlainElement.assign(text)] if text is not None else []}


async def _test_text_matchers():
    cases = (
        (Match("Pong!"), "Pong!", "Pong"),
        (Contains("pong"), "Pong!", "Ping!"),
        (Contains("pong", case_sensitive=True), "pong!", "Pong!"),
        (StartsWith("Pong"), "Pong!", "Say Pong!"),
        (EndsWith("Pong!"), "Say Pong!", "Pong! now"),
        (Regex(r"^Pong[0-9]+!$"), "Pong42!", "Pong!"),
    )
    for matcher, accepted, rejected in cases:
        assert await matcher.match(_output(accepted)), repr(matcher)
        assert not await matcher.match(_output(rejected)), repr(matcher)
    return True


async def _test_output_matchers():
    present, empty = _output("Pong!"), _output(None)
    assert await AnyOutput().match(present)
    assert not await AnyOutput().match(empty)
    assert not await AnyOutput().match(_output("执行命令时发生错误"))
    assert await Empty().match(empty) and not await Empty().match(present)
    for matcher in (Length(eq=1), Length(ge=1)):
        assert await matcher.match(present) and not await matcher.match(empty), repr(matcher)
    assert await NoException().match(present)
    assert not await NoException().match({"exception": ValueError("boom")})
    return True


async def _test_predicate_matcher():
    def has_output(result):
        return bool(result.get("output"))

    async def async_has_output(result):
        return has_output(result)

    for predicate in (has_output, async_has_output):
        matcher = Predicate(predicate)
        assert await matcher.match(_output("Pong!"))
        assert not await matcher.match(_output(None))
    return True


async def _test_combinators():
    result = _output("Pong!")
    matches = {True: Match("Pong!"), False: Match("Ping!")}
    # 2 种写法均覆盖全部布尔组合，防止恒真、恒假或仅检查第一个条件。
    for left, right, conjunction, disjunction in (
        (True, True, True, True),
        (True, False, False, True),
        (False, True, False, True),
        (False, False, False, False),
    ):
        a, b = matches[left], matches[right]
        for matcher in (All(a, b), a & b):
            assert await matcher.match(result) is conjunction, repr(matcher)
        for matcher in (Any(a, b), a | b):
            assert await matcher.match(result) is disjunction, repr(matcher)
    for value, matcher in matches.items():
        assert await Not(matcher).match(result) is not value
        assert await (~matcher).match(result) is not value
    return True


async def _test_has_i18n_structural_and_params():
    assert str(HasI18N("coin.message.single.prompt")) == "HasI18N('coin.message.single.prompt')"
    assert str(HasI18N("coin.message.all.prompt", count=2)) == "HasI18N('coin.message.all.prompt', count=2)"
    # key 声明为仅位置参数，确保模板参数名为 key 时可正常接收。
    assert HasI18N("coin.message.single.prompt", key="custom").params == {"key": "custom"}

    result = {
        "output": [PlainElement.assign("…有 2 枚是正面，3 枚是反面")],
        "i18n": [
            I18NRecord("coin.message.mix.head_and_tail", {"head": 2, "tail": "3"}),
            I18NRecord(
                "parser.module.disabled.prompt",
                {"module": "coin", "cmd": ActionTextElement.assign("~enable coin")},
            ),
        ],
    }

    assert await HasI18N("coin.message.mix.head_and_tail").match(result)
    assert await HasI18N("coin.message.mix.head_and_tail", head=2).match(result)
    assert await HasI18N("coin.message.mix.head_and_tail", head="2", tail=3).match(result)
    assert not await HasI18N("coin.message.mix.head_and_tail", head=2, tail=4).match(result)
    assert not await HasI18N("coin.message.mix.head_and_tail", head=2, missing=1).match(result)
    assert not await HasI18N("coin.message.single.prompt").match(result)

    assert await HasI18N("parser.module.disabled.prompt", module="coin", cmd=Contains("enable coin")).match(result)
    assert await HasI18N("parser.module.disabled.prompt", module="coin", cmd="~enable coin").match(result)
    assert not await HasI18N("parser.module.disabled.prompt", module="coin", cmd=Contains("disable")).match(result)

    async def async_is_three(value):
        return int(value) == 3

    assert await HasI18N("coin.message.mix.head_and_tail", head=lambda v: int(v) > 1, tail=async_is_three).match(result)
    assert not await HasI18N("coin.message.mix.head_and_tail", head=lambda v: int(v) > 5).match(result)
    return True


async def _test_has_i18n_embedded_and_collect():
    plain = PlainElement.assign("{I18N:coin.message.mix.head_and_tail,head=2,tail=3}")
    markdown = MarkdownElement.assign("**{I18N:coin.message.single.prompt}**")
    embed_list = EmbedElement.assign(
        title="{I18N:core.message.admin.list}",
        description="{I18N:coin.message.all.prompt,count=4}",
        author="{I18N:coin.message.single.head}",
        footer="{I18N:coin.message.single.tail}",
        fields=[EmbedFieldElement.assign("{I18N:core.message.module.enable.success,module=coin}", "{I18N:bot_name}")],
    )
    embed_single = EmbedElement.assign(
        fields=EmbedFieldElement.assign("{I18N:coin.message.nocoin}", "{I18N:coin.message.invalid.amount}"),
    )
    card = CardElement.assign(
        title="{I18N:coin.message.all.head}",
        description="{I18N:coin.message.all.tail}",
    )
    action_text = ActionTextElement.assign(
        I18NContextElement.assign("coin.message.invalid.out_of_range", max=10),
        show=I18NContextElement.assign("coin.message.all.stand"),
    )
    nodes = MessageNodes.assign([MessageChain.assign([plain, markdown])])

    node_records = collect_i18n_records(nodes)
    assert [record.key for record in node_records] == ["coin.message.mix.head_and_tail", "coin.message.single.prompt"]
    assert await HasI18N("coin.message.mix.head_and_tail", head=2, tail=3).match(
        {"output": [PlainElement.assign("…有 2 枚是正面，3 枚是反面")], "i18n": node_records}
    )

    embed_records = collect_i18n_records([embed_list, embed_single, card, action_text])
    embed_keys = [record.key for record in embed_records]
    for expected_key in (
        "core.message.admin.list",
        "coin.message.all.prompt",
        "coin.message.single.head",
        "coin.message.single.tail",
        "core.message.module.enable.success",
        "bot_name",
        "coin.message.nocoin",
        "coin.message.invalid.amount",
        "coin.message.all.head",
        "coin.message.all.tail",
        "coin.message.invalid.out_of_range",
        "coin.message.all.stand",
    ):
        assert expected_key in embed_keys, expected_key
    assert await HasI18N("core.message.module.enable.success", module="coin").match(
        {"output": [PlainElement.assign("成功：已启用模块“coin”。")], "i18n": embed_records}
    )

    # 即使 as_sendable() 原地改写 kwargs，提前采集的记录仍保留原始参数。
    cmd_element = ActionTextElement.assign("~enable coin")
    chain = MessageChain.assign(
        I18NContextElement.assign("parser.module.disabled.prompt", module="coin", cmd=cmd_element)
    )
    captured = collect_i18n_records(chain)
    rendered = chain.as_sendable()
    assert isinstance(captured[0].kwargs["cmd"], ActionTextElement)
    assert await HasI18N("parser.module.disabled.prompt", module="coin", cmd=Contains("enable coin")).match(
        {"output": rendered.values, "i18n": captured}
    )
    return True


async def _test_has_i18n_fallback_and_integrity():
    assert await HasI18N("coin.message.single.prompt").match(_output("你抛了 1 枚硬币…"))
    assert await HasI18N("coin.message.all.prompt", count=3).match(_output("你抛了 3 枚硬币…"))
    assert not await HasI18N("coin.message.all.prompt", count=4).match(_output("你抛了 3 枚硬币…"))
    assert not await HasI18N("coin.message.all.prompt").match(_output("你抛了 3 枚硬币…"))
    assert not await HasI18N("coin.message.all.prompt", count=Contains("3")).match(_output("你抛了 3 枚硬币…"))

    # 缺失键名时直接抛出 KeyError，包裹在 Not 中时同样抛出该异常。
    for matcher in (HasI18N("nonexistent.i18n.key"), Not(HasI18N("nonexistent.i18n.key"))):
        try:
            await matcher.match(_output("任意文本"))
        except KeyError:
            pass
        else:
            raise AssertionError(f"Expected KeyError for {matcher!r}")

    unexpanded_var = {
        "output": [PlainElement.assign("你抛了 ${count} 枚硬币…")],
        "i18n": [I18NRecord("coin.message.all.prompt", {"count": 2})],
    }
    assert not await HasI18N("coin.message.all.prompt", count=2).match(unexpanded_var)

    unexpanded_code = {
        "output": [PlainElement.assign("{I18N:coin.message.single.prompt}")],
        "i18n": [I18NRecord("coin.message.single.prompt", {})],
    }
    assert not await HasI18N("coin.message.single.prompt").match(unexpanded_code)

    unexpanded_term = {
        "output": [PlainElement.assign("此命令仅限该{TERM:target}的管理员使用，请联系管理员执行此命令。")],
        "i18n": [I18NRecord("parser.admin.permission.denied.command", {})],
    }
    assert not await HasI18N("parser.admin.permission.denied.command").match(unexpanded_term)
    return True


@func_case
async def test_expectations(tester: Tester):
    """Expectation 的文本、空输出、异常、自定义检查、多语言与组合条件测试。"""
    await tester.test(_test_text_matchers, "文本匹配器正反例与大小写敏感测试")
    await tester.test(_test_output_matchers, "输出数量、空输出和异常匹配测试")
    await tester.test(_test_predicate_matcher, "同步与异步 Predicate 正反例测试")
    await tester.test(_test_combinators, "组合匹配器与运算符真值表测试")
    await tester.test(_test_has_i18n_structural_and_params, "HasI18N 结构化键名与多种参数匹配测试")
    await tester.test(_test_has_i18n_embedded_and_collect, "HasI18N 嵌套消息元素采集与快照隔离测试")
    await tester.test(_test_has_i18n_fallback_and_integrity, "HasI18N 渲染回退、未知键名抛出异常与占位符完整性测试")
    return tester
