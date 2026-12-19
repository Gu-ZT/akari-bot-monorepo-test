"""akaribot.smtp 邮件构建与发送测试。"""

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from unittest.mock import MagicMock, patch

from akaribot.smtp import SmtpSettings, build_email_message, send_email, send_message
from akaribot.testing import Tester, func_case


def _settings(**overrides) -> SmtpSettings:
    values = {
        "host": "smtp.example.com",
        "port": 587,
        "username": "bot@example.com",
        "password": "app-password",
        "sender": "bot@example.com",
        "recipients": ("ops@example.com", "backup@example.com"),
        "starttls": True,
    }
    values.update(overrides)
    return SmtpSettings(**values)


def _test_build_message_headers_and_parts():
    date = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    message = build_email_message(
        "subject",
        "body",
        "<html><body>body</body></html>",
        sender="bot@example.com",
        recipients=["ops@example.com", "backup@example.com"],
        date=date,
        unsubscribe_url="https://example.com/unsubscribe",
        inline_logo=b"logo",
    )
    html_part = message.get_body(preferencelist=("html",))
    inline_logo = [part for part in message.walk() if part.get("Content-ID") == "<akaribot_logo>"]
    return (
        message["Subject"] == "subject"
        and message["From"] == "bot@example.com"
        and message["To"] == "ops@example.com, backup@example.com"
        and message["List-Unsubscribe"] == "<https://example.com/unsubscribe>"
        and parsedate_to_datetime(message["Date"]).tzinfo is not None
        and message.get_body(preferencelist=("plain",)).get_content().strip() == "body"
        and "body" in html_part.get_content()
        and len(inline_logo) == 1
        and inline_logo[0].get_content_type() == "image/png"
        and inline_logo[0].get_payload(decode=True) == b"logo"
    )


def _test_build_plain_message_without_logo():
    message = build_email_message("subject", "body", recipients=["ops@example.com"], inline_logo=b"logo")
    return message.get_body(preferencelist=("html",)) is None and all(
        part.get("Content-ID") != "<akaribot_logo>" for part in message.walk()
    )


def _test_starttls_and_login():
    smtp = MagicMock()
    smtp_context = smtp.__enter__.return_value
    with patch("akaribot.smtp.smtplib.SMTP", return_value=smtp) as smtp_constructor:
        send_email(_settings(), "subject", "body")

    return (
        smtp_constructor.call_args.args == ("smtp.example.com", 587)
        and smtp_context.ehlo.called
        and smtp_context.starttls.called
        and smtp_context.login.call_args.args == ("bot@example.com", "app-password")
        and smtp_context.send_message.call_args.args[0]["To"] == "ops@example.com, backup@example.com"
    )


def _test_ssl_connection_and_timeout():
    smtp = MagicMock()
    with (
        patch("akaribot.smtp.smtplib.SMTP_SSL", return_value=smtp) as ssl_constructor,
        patch("akaribot.smtp.smtplib.SMTP") as plain_constructor,
    ):
        send_message(_settings(use_ssl=True, timeout=15), build_email_message("subject", "body"))

    return (
        ssl_constructor.call_args.args == ("smtp.example.com", 587)
        and ssl_constructor.call_args.kwargs == {"timeout": 15}
        and not plain_constructor.called
        and smtp.__enter__.return_value.send_message.called
    )


def _test_send_without_username_skips_login():
    smtp = MagicMock()
    smtp_context = smtp.__enter__.return_value
    with patch("akaribot.smtp.smtplib.SMTP", return_value=smtp):
        send_message(_settings(username="", starttls=False), build_email_message("subject", "body"))
    return not smtp_context.starttls.called and not smtp_context.login.called and smtp_context.send_message.called


@func_case
async def test_smtp(tester: Tester):
    """akaribot.smtp 邮件构建与发送测试"""
    await tester.test(_test_build_message_headers_and_parts, "邮件头部、正文与内嵌 Logo 构建测试")
    await tester.test(_test_build_plain_message_without_logo, "无网页正文时不嵌入 Logo 测试")
    await tester.test(_test_starttls_and_login, "STARTTLS 与登录发送测试")
    await tester.test(_test_ssl_connection_and_timeout, "SMTPS 连接与超时传递测试")
    await tester.test(_test_send_without_username_skips_login, "无用户名时跳过登录与 STARTTLS 测试")
    return tester
