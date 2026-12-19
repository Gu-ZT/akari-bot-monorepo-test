"""QQBot 客户端构造配置测试。"""

from unittest.mock import patch

from akaribot.adapters.qqbot.config import QQBotConfig
from akaribot.testing import Tester, func_case

with patch.object(QQBotConfig, "enable", False):
    import akaribot.adapters.qqbot.bot as qqbot_bot


def _test_certification_selects_proactive_rate_limit() -> bool:
    with patch.object(QQBotConfig, "qq_bot_certified", False):
        unverified = qqbot_bot._build_client()
    with patch.object(QQBotConfig, "qq_bot_certified", True):
        certified = qqbot_bot._build_client()
    return (
        unverified.http.rate_limiter.certification == "unverified"
        and certified.http.rate_limiter.certification == "certified"
    )


def _test_webhook_transport_uses_configured_endpoint() -> bool:
    with (
        patch.object(QQBotConfig, "qq_use_webhook", True),
        patch.object(QQBotConfig, "qq_webhook_host", "127.0.0.1"),
        patch.object(QQBotConfig, "qq_webhook_port", 9091),
        patch.object(QQBotConfig, "qq_webhook_path", "/qqbot"),
    ):
        client = qqbot_bot._build_client()
    return (
        client._transport_mode == "webhook"
        and client._webhook_host == "127.0.0.1"
        and client._webhook_port == 9091
        and client._webhook_path == "/qqbot"
    )


def _test_webhook_endpoint_values_are_coerced() -> bool:
    # 配置项值的类型填写错误时仅记录告警并保留原始值，传递至 SDK 前必须先转换类型。
    with (
        patch.object(QQBotConfig, "qq_use_webhook", True),
        patch.object(QQBotConfig, "qq_webhook_host", "0.0.0.0"),
        patch.object(QQBotConfig, "qq_webhook_port", "9092"),
        patch.object(QQBotConfig, "qq_webhook_path", "/qqbot"),
    ):
        client = qqbot_bot._build_client()
    return client._webhook_port == 9092


@func_case
async def test_qqbot_transport(tester: Tester):
    """akaribot.adapters.qqbot.bot 客户端构造配置测试。"""
    await tester.test(_test_certification_selects_proactive_rate_limit, "主动消息认证档位映射测试")
    await tester.test(_test_webhook_transport_uses_configured_endpoint, "Webhook 传输使用配置端点测试")
    await tester.test(_test_webhook_endpoint_values_are_coerced, "Webhook 端点配置类型转换测试")
