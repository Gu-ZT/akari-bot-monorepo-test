"""SMTP 邮件构建与发送工具。"""

from __future__ import annotations

import smtplib
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import format_datetime
from typing import Any, cast

EMAIL_LOGO_CID = "akaribot_logo"


@dataclass(frozen=True, slots=True)
class SmtpSettings:
    """SMTP 服务器连接与账号设置。"""

    host: str
    port: int = 587
    username: str = ""
    password: str = ""
    sender: str = ""
    recipients: tuple[str, ...] = ()
    use_ssl: bool = False
    starttls: bool = True
    timeout: float | None = None


def build_email_message(
    subject: str,
    text_body: str,
    html_body: str | None = None,
    *,
    sender: str = "",
    recipients: Iterable[str] = (),
    date: datetime | None = None,
    unsubscribe_url: str = "",
    inline_logo: bytes | None = None,
) -> EmailMessage:
    """构建包含纯文本与可选网页正文的邮件消息。

    :param subject: 邮件标题。
    :param text_body: 纯文本正文。
    :param html_body: 网页正文，省略时仅包含纯文本正文。
    :param sender: 发件人名称。
    :param recipients: 收件人列表。
    :param date: 发信时间，省略时使用当前 UTC 时间。
    :param unsubscribe_url: 退订链接，填写后写入 List-Unsubscribe 标头。
    :param inline_logo: 内嵌 Logo 图片数据，仅在提供网页正文时使用。
    :return: 邮件消息对象。
    """
    message = EmailMessage()
    message["Date"] = format_datetime(date or datetime.now(UTC), usegmt=True)
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = ", ".join(recipients)
    if unsubscribe_url:
        message["List-Unsubscribe"] = f"<{unsubscribe_url}>"
    message.set_content(text_body)
    if html_body is not None:
        message.add_alternative(html_body, subtype="html")
        if inline_logo is not None:
            parts = cast(list[EmailMessage], message.get_payload())
            # add_alternative() 将网页正文追加为最后一个子消息，Logo 内嵌至该部分。
            parts[-1].add_related(inline_logo, maintype="image", subtype="png", cid=f"<{EMAIL_LOGO_CID}>")
    return message


def send_message(settings: SmtpSettings, message: EmailMessage) -> None:
    """通过 SMTP 或 SMTPS 连接发送邮件消息。

    :param settings: SMTP 服务器连接与账号设置。
    :param message: 待发送的邮件消息。
    """
    smtp_kwargs: dict[str, Any] = {} if settings.timeout is None else {"timeout": settings.timeout}
    if settings.use_ssl:
        with smtplib.SMTP_SSL(settings.host, int(settings.port), **smtp_kwargs) as server:
            if settings.username:
                server.login(settings.username, settings.password)
            server.send_message(message)
        return

    with smtplib.SMTP(settings.host, int(settings.port), **smtp_kwargs) as server:
        server.ehlo()
        if settings.starttls:
            server.starttls()
        if settings.username:
            server.login(settings.username, settings.password)
        server.send_message(message)


def send_email(
    settings: SmtpSettings,
    subject: str,
    text_body: str,
    html_body: str | None = None,
    *,
    date: datetime | None = None,
    unsubscribe_url: str = "",
    inline_logo: bytes | None = None,
) -> None:
    """构建邮件消息并通过 SMTP 发送。

    :param settings: SMTP 服务器连接与账号设置。
    :param subject: 邮件标题。
    :param text_body: 纯文本正文。
    :param html_body: 网页正文，省略时仅包含纯文本正文。
    :param date: 发信时间，省略时使用当前 UTC 时间。
    :param unsubscribe_url: 退订链接，填写后写入 List-Unsubscribe 标头。
    :param inline_logo: 内嵌 Logo 图片数据，仅在提供网页正文时使用。
    """
    message = build_email_message(
        subject,
        text_body,
        html_body,
        sender=settings.sender or settings.username,
        recipients=settings.recipients,
        date=date,
        unsubscribe_url=unsubscribe_url,
        inline_logo=inline_logo,
    )
    send_message(settings, message)


__all__ = ["EMAIL_LOGO_CID", "SmtpSettings", "build_email_message", "send_email", "send_message"]
