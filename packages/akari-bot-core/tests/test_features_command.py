"""features 命令集成测试，验证当前会话与主动获取会话的特性对照。"""

from unittest.mock import patch

import akaribot.core.builtins.bot as bot_module
from akaribot.core.builtins.session.features import Features
from akaribot.testing import ContainsAll, HasI18N, Tester, func_case
from akaribot.core.services.session import inject_features


@func_case
async def test_features(tester: Tester):
    """features 命令测试。"""
    await tester.integrate(
        "~features",
        HasI18N("core.message.features.prompt", target="TEST")
        & ContainsAll("support_image", "require_check_dirty_words"),
        "features 应逐项列出会话的特性标志",
    )

    real_fetch = bot_module.Bot.fetch_target

    async def degraded_fetch(target_id, sender_id=None, create=False):
        fetched = await real_fetch(target_id, sender_id, create)
        if not fetched:
            return fetched
        return inject_features(fetched, Features(support_image=True, require_enable_modules=False))

    with patch.object(bot_module.Bot, "fetch_target", degraded_fetch):
        await tester.integrate(
            "~features",
            HasI18N("core.message.features.diff", count=2) & ContainsAll("*support_image", "*require_enable_modules"),
            "features 应标注两端不一致的特性并显示差异数量",
        )

    async def failed_fetch(target_id, sender_id=None, create=False):
        return None

    with patch.object(bot_module.Bot, "fetch_target", failed_fetch):
        await tester.integrate(
            "~features",
            HasI18N("core.message.features.fetch.failed") & HasI18N("message.unknown"),
            "features 在主动获取失败时应将右侧列标注为未知",
        )

    return tester
