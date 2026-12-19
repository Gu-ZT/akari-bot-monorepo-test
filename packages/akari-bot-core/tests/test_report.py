"""上报服务单元测试。"""

import sys
from unittest.mock import AsyncMock, MagicMock, patch

from akaribot.core.config.base import SMTPConfig, SMTPSecretConfig
from akaribot.core.smtp import email_report_enabled, send_email, send_report
from akaribot.testing import Tester, func_case


async def _test_email_takes_priority_over_targets():
    direct_sender = AsyncMock()
    with (
        patch.object(SMTPConfig, "enable_email_report", True),
        patch.object(SMTPConfig, "smtp_host", "smtp.example.com"),
        patch.object(SMTPConfig, "smtp_recipients", ["ops@example.com"]),
        patch("akaribot.core.smtp.send_email") as send_email,
    ):
        await send_report("message", "subject", "body", direct_sender=direct_sender, targets=["target"])

    return send_email.call_args.args == ("[AkariBot] subject", "body") and not direct_sender.called


async def _test_email_subject_and_body_are_localized():
    direct_sender = AsyncMock()
    body = "{I18N:error.message.report,command=test}\ntrace"
    with (
        patch.object(SMTPConfig, "enable_email_report", True),
        patch.object(SMTPConfig, "smtp_host", "smtp.example.com"),
        patch.object(SMTPConfig, "smtp_recipients", ["ops@example.com"]),
        patch("akaribot.core.smtp.send_email") as send_email,
    ):
        await send_report(
            [],
            "{I18N:smtp.report.subject.error.rpc,method=test}",
            body,
            direct_sender=direct_sender,
            targets=[],
        )

    subject, localized_body = send_email.call_args.args
    return "{I18N:" not in subject and "{I18N:" not in localized_body and "test" in subject and "test" in localized_body


async def _test_targets_are_used_without_email():
    direct_sender = AsyncMock()
    bot = MagicMock()
    bot.fetch_union_target_list = AsyncMock(return_value=["target-a", "target-b"])
    bot.pick_channel_heads = AsyncMock(return_value=["target-a"])
    with (
        patch.object(SMTPConfig, "enable_email_report", False),
        patch("akaribot.core.smtp.get_bot", return_value=bot),
    ):
        await send_report("message", "subject", "body", direct_sender=direct_sender, targets=["report"])

    return (
        bot.fetch_union_target_list.await_args.args == (["report"],)
        and bot.pick_channel_heads.await_args.args == (["target-a", "target-b"],)
        and direct_sender.await_args.args == ("target-a", "message")
    )


async def _test_no_targets_does_not_send():
    direct_sender = AsyncMock()
    with patch.object(SMTPConfig, "enable_email_report", False):
        await send_report("message", "subject", "body", direct_sender=direct_sender, targets=[])
    return not direct_sender.called


async def _test_email_disabled_without_smtp_package():
    direct_sender = AsyncMock()
    with (
        patch.object(SMTPConfig, "enable_email_report", True),
        patch.object(SMTPConfig, "smtp_host", "smtp.example.com"),
        patch.object(SMTPConfig, "smtp_recipients", ["ops@example.com"]),
        patch.dict(sys.modules, {"akaribot.smtp": None}),
    ):
        enabled = email_report_enabled()
        await send_report("message", "subject", "body", direct_sender=direct_sender, targets=[])
    return enabled is False and not direct_sender.called


async def _test_send_email_delegates_to_smtp_package():
    send_message = MagicMock()
    with (
        patch.object(SMTPConfig, "smtp_host", "smtp.example.com"),
        patch.object(SMTPConfig, "smtp_port", 587),
        patch.object(SMTPConfig, "smtp_sender", "bot@example.com"),
        patch.object(SMTPConfig, "smtp_username", "bot@example.com"),
        patch.object(SMTPConfig, "smtp_starttls", True),
        patch.object(SMTPConfig, "smtp_ssl", False),
        patch.object(SMTPSecretConfig, "smtp_password", "app-password"),
        patch.object(SMTPConfig, "smtp_recipients", ["ops@example.com"]),
        patch("akaribot.smtp.send_message", send_message),
    ):
        send_email("subject", "body", timeout=15)

    settings, message = send_message.call_args.args
    return (
        settings.host == "smtp.example.com"
        and settings.port == 587
        and settings.username == "bot@example.com"
        and settings.password == "app-password"
        and settings.recipients == ("ops@example.com",)
        and settings.timeout == 15
        and message["From"] == "bot@example.com"
        and message["To"] == "ops@example.com"
        and message["Subject"] == "subject"
        and "body" in message.get_body(preferencelist=("plain",)).get_content()
    )


@func_case
async def test_report(tester: Tester):
    """akaribot.core.smtp 模块 SMTP 与场景上报路由测试"""
    await tester.test(_test_email_takes_priority_over_targets, "SMTP 优先于场景上报测试")
    await tester.test(_test_email_subject_and_body_are_localized, "邮件标题与正文本地化测试")
    await tester.test(_test_targets_are_used_without_email, "未启用 SMTP 时场景上报测试")
    await tester.test(_test_no_targets_does_not_send, "无上报场景时跳过测试")
    await tester.test(_test_email_disabled_without_smtp_package, "缺少 smtp 可选依赖组时停用邮件上报")
    await tester.test(_test_send_email_delegates_to_smtp_package, "邮件配置与内容传递给 smtp 包")
    return tester
