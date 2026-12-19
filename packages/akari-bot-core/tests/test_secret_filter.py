"""出站发送流程敏感信息拦截的元素覆盖与各路径测试。"""

import time
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from akaribot.core.builtins.bot import Bot
from akaribot.core.builtins.message.chain import MessageChain, MessageNodes
from akaribot.core.builtins.message.elements import EmbedElement, URLElement
from akaribot.core.builtins.message.internal import (
    ActionText,
    Button,
    ButtonFrame,
    ButtonRows,
    Card,
    I18NContext,
    Markdown,
    Plain,
    Raw,
)
from akaribot.core.builtins.parser.hooks import ParserHookExecutor
from akaribot.core.builtins.parser.hooks import dispatch as hook_dispatch
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.core.builtins.session.internal import MessageSession
from akaribot.core.constants import Secret
from akaribot.core.queue.contracts import PlatformAPI
from akaribot.testing import Tester, func_case

SECRET = "TEST-SECRET-9F3A"
UNSAFE_KECODE = MessageChain.assign(I18NContext("error.message.chain.unsafe")).to_kecode()


@contextmanager
def _secret_registered(value: str = SECRET):
    saved = set(Secret.data)
    Secret.add(value)
    try:
        yield value
    finally:
        Secret.data.clear()
        Secret.data.update(saved)


def _make_session_info() -> SessionInfo:
    return SessionInfo(
        target_id="TEST|Group|secret",
        target_from="TEST|Group",
        client_name="TEST",
        sender_id="TEST|secret",
        support_private_msg=True,
        require_enable_modules=False,
    )


@contextmanager
def _patched_hooks():
    manager = SimpleNamespace(modules={}, parser_hook_subscriptions={})
    with patch.object(hook_dispatch, "_executor", ParserHookExecutor(manager)):
        yield


def _leaking_chains():
    return {
        "plain": MessageChain.assign(Plain(f"ip {SECRET}")),
        "markdown": MessageChain.assign(Markdown(f"ip {SECRET}")),
        "url": MessageChain.assign(URLElement.assign(f"https://example.com/{SECRET}")),
        "embed": MessageChain.assign(EmbedElement.assign(title="t", description=f"ip {SECRET}")),
        "card-title": MessageChain.assign(Card(title=f"ip {SECRET}")),
        "card-description": MessageChain.assign(Card(description=f"ip {SECRET}")),
        "card-url": MessageChain.assign(Card(url=f"https://example.com/{SECRET}")),
        "card-pic-url": MessageChain.assign(Card(pic_url=f"https://example.com/{SECRET}.png")),
        "i18n": MessageChain.assign(I18NContext("error.message.chain.empty", value=SECRET)),
        "i18n-nested-chain": MessageChain.assign(
            I18NContext("error.message.chain.empty", value=MessageChain.assign(f"ip {SECRET}"))
        ),
        "action-text": MessageChain.assign(ActionText(f"ip {SECRET}")),
        "action-show": MessageChain.assign(ActionText("echo", show=f"ip {SECRET}")),
        "button": MessageChain.assign(Button(f"ip {SECRET}", "cb")),
        "button-frame": MessageChain.assign(ButtonFrame([ButtonRows.assign([Button(f"ip {SECRET}", "cb")])])),
        "raw": MessageChain.assign(Raw(f"ip {SECRET}")),
    }


def _test_is_safe_covers_rendered_elements():
    try:
        if not MessageChain.assign("Hello").is_safe:
            return False
        with _secret_registered():
            if not all(not chain.is_safe for chain in _leaking_chains().values()):
                return False
            nodes = MessageNodes.assign([MessageChain.assign(f"ip {SECRET}")])
            return not nodes.is_safe
    except Exception:
        return False


async def _test_send_message_replaces_leaking_chains():
    session = MessageSession(_make_session_info())
    try:
        with _patched_hooks(), _secret_registered():
            for label, chain in _leaking_chains().items():
                sent = []

                async def platform(_session_info, message, **kwargs):
                    sent.append(message)
                    return ["id"]

                with patch.object(PlatformAPI, "send_message", AsyncMock(side_effect=platform)):
                    await session.send_message(chain, quote=False)
                if len(sent) != 1 or sent[0].to_kecode() != UNSAFE_KECODE:
                    return False

            # 明确停用检查时保持放行行为。
            sent = []

            async def allow_platform(_session_info, message, **kwargs):
                sent.append(message)
                return ["id"]

            with patch.object(PlatformAPI, "send_message", AsyncMock(side_effect=allow_platform)):
                await session.send_message(Plain(f"ip {SECRET}"), disable_secret_check=True)
            return len(sent) == 1 and SECRET in sent[0].to_kecode()
    except Exception:
        return False


async def _test_post_message_replaces_leaking_chains():
    session_info = _make_session_info()
    try:
        with _patched_hooks(), _secret_registered():
            for label, chain in _leaking_chains().items():
                posted = []
                platform = SimpleNamespace(
                    submit=AsyncMock(side_effect=lambda _s, m, _n="": posted.append(m) or ["id"])
                )
                with (
                    patch.object(Bot, "pick_channel_heads", AsyncMock(return_value=[session_info])),
                    patch("akaribot.core.builtins.bot.enable_analytics", False),
                    patch.object(PlatformAPI, "post_message", platform),
                ):
                    await Bot.post_message("test", chain, session_list=[session_info])
                if len(posted) != 1 or posted[0].to_kecode() != UNSAFE_KECODE:
                    return False
            return True
    except Exception:
        return False


async def _test_bot_send_private_message_replaces_leaking_chains():
    session_info = _make_session_info()
    try:
        with _patched_hooks(), _secret_registered():
            for label, chain in _leaking_chains().items():
                sent = []

                async def platform(_session_info, _user_id, message):
                    sent.append(message)
                    return ["id"]

                with patch.object(PlatformAPI, "send_private_msg", AsyncMock(side_effect=platform)):
                    await Bot.send_private_message(session_info, chain)
                if len(sent) != 1 or sent[0].to_kecode() != UNSAFE_KECODE:
                    return False
            return True
    except Exception:
        return False


async def _test_card_text_is_filtered_and_localized():
    session_info = _make_session_info()
    session_info.support_card = True
    session = MessageSession(session_info)
    blocked_word = "card-filter-fixture"
    url = f"https://example.com/{blocked_word}"
    sent = []

    async def platform(_session_info, message, **_kwargs):
        sent.append(message)
        return ["id"]

    with (
        _patched_hooks(),
        patch.dict("akaribot.core.builtins.filter.badword_rules", {"card": [blocked_word]}, clear=True),
        patch.object(PlatformAPI, "send_message", AsyncMock(side_effect=platform)),
    ):
        await session.send_message(
            Card(
                title=f"{{I18N:message.selected}} {blocked_word}",
                description=f"{blocked_word} {{I18N:message.selected}}",
                url=url,
                pic_url=f"{url}.png",
            ),
            quote=False,
        )

    card = sent[0].values[0]
    selected = session_info.locale.t("message.selected")
    return (
        blocked_word not in card.title
        and blocked_word not in card.description
        and selected in card.title
        and selected in card.description
        and "{I18N:" not in card.title
        and "{I18N:" not in card.description
        and card.url == url
        and card.pic_url == f"{url}.png"
    )


def _test_secret_update_registers_batch():
    saved = set(Secret.data)
    try:
        Secret.data.clear()
        Secret.update(["batch-one", "batch-two"])
        return Secret.check("contains batch-one") and Secret.check("contains batch-two")
    finally:
        Secret.data.clear()
        Secret.data.update(saved)


def _test_secret_check_uppercases_once():
    class CountingStr(str):
        upper_calls = 0

        def upper(self):
            type(self).upper_calls += 1
            return super().upper()

    saved = set(Secret.data)
    try:
        Secret.data.clear()
        Secret.update([f"sec-{i}" for i in range(20)])
        CountingStr.upper_calls = 0
        sample = CountingStr("plain message without match")
        found = Secret.check(sample)
        return found is False and CountingStr.upper_calls == 1
    finally:
        Secret.data.clear()
        Secret.data.update(saved)


def _test_filter_badwords_overlap_and_lazy_i18n():
    import akaribot.core.builtins.filter as badword_filter

    rules = {
        "short": ["ab", "bad"],
        "long": ["bcde", "abcd"],
        "dup": ["ab"],
    }
    with patch.dict(badword_filter.badword_rules, rules, clear=True):
        # 交错重叠区间按长词优先，短词 ab 与长词 bcde 存在重叠时跳过 ab。
        staggered = badword_filter.filter_badwords("abcde")
        if not staggered.startswith("a{I18N:check.redacted") or "reason=long" not in staggered:
            return False

        # 同起点前缀重叠按长词优先。
        prefixed = badword_filter.filter_badwords("abcd")
        if "reason=long" not in prefixed or "ab" in prefixed:
            return False

        # 重复词按词库声明顺序保留首个分类，AT / KE 保护区间保持原样。
        protected = badword_filter.filter_badwords("ab <AT:TEST|1|abcd> [KE:foo,key=bad]")
        if "<AT:TEST|1|abcd>" not in protected or "reason=short" not in protected or "reason=dup" in protected:
            return False

        # 未匹配任何屏蔽词时不得构造 I18NContext。
        with patch.object(badword_filter, "I18NContext", side_effect=AssertionError("unexpected I18NContext")):
            if (
                badword_filter.filter_badwords("clean text without sensitive words")
                != "clean text without sensitive words"
            ):
                return False

        # 词库更新后缓存立即失效。
        badword_filter.badword_rules["short"] = ["newly_added"]
        updated = badword_filter.filter_badwords("hit newly_added ok")
        return "newly_added" not in updated and "reason=short" in updated


def _test_filter_badwords_5000_words_fast():
    import akaribot.core.builtins.filter as badword_filter

    words = [f"敏感词{i:04d}" for i in range(2500)] + [f"badword_{i:04d}" for i in range(2500)]
    sample_clean = "这是一条常规群聊测试消息，用来验证五千个屏蔽词规模下的匹配性能 hello world 1234567890"
    sample_hit = "消息里出现敏感词2499和badword_1234需要被准确替换为占位文本"

    with patch.dict(badword_filter.badword_rules, {"cjk": words[:2500], "en": words[2500:]}, clear=True):
        # 首次调用触发自动机构建并缓存。
        if badword_filter.filter_badwords(sample_clean) != sample_clean:
            return False
        hit_result = badword_filter.filter_badwords(sample_hit)
        if "敏感词2499" in hit_result or "badword_1234" in hit_result:
            return False

        iterations = 100
        start = time.perf_counter()
        for _ in range(iterations):
            badword_filter.filter_badwords(sample_clean)
        elapsed_ms = (time.perf_counter() - start) * 1000.0 / iterations
        return elapsed_ms < 1.0


@func_case
async def test_secret_filter(tester: Tester):
    """出站发送流程敏感信息拦截测试"""
    await tester.test(_test_is_safe_covers_rendered_elements, "is_safe 覆盖全部会渲染文本的元素")
    await tester.test(_test_send_message_replaces_leaking_chains, "send_message 拦截敏感信息并保留明确放行")
    await tester.test(_test_post_message_replaces_leaking_chains, "post_message 拦截敏感信息")
    await tester.test(_test_bot_send_private_message_replaces_leaking_chains, "Bot.send_private_message 拦截敏感信息")
    await tester.test(_test_card_text_is_filtered_and_localized, "卡片文案过滤词库并解析本地化，链接保持完整")
    await tester.test(_test_secret_update_registers_batch, "Secret.update 记录批量密钥")
    await tester.test(_test_secret_check_uppercases_once, "Secret.check 单次调用仅转换 1 次大写")
    await tester.test(_test_filter_badwords_overlap_and_lazy_i18n, "filter_badwords 重叠优先级与按需 I18N 求值")
    await tester.test(_test_filter_badwords_5000_words_fast, "filter_badwords 5000 词表平均耗时低于 1 ms")
    return tester
