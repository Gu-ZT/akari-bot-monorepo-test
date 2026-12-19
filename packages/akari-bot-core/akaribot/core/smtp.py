import asyncio
import smtplib
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import format_datetime
from typing import TYPE_CHECKING, Any, Awaitable, Callable, cast

from akaribot.core.builtins.bot.accessor import get_bot
from akaribot.core.builtins.message.chain import Chainable, MessageChain
from akaribot.core.builtins.types import MessageElement
from akaribot.core.config.base import BaseConfig, CoreConfig, SMTPConfig, SMTPSecretConfig
from akaribot.core.i18n import Locale, safe_strftime
from akaribot.core.logger import Logger
from akaribot.core.utils.brand import find_brand_asset
from akaribot.core.utils.timezone import core_now

if TYPE_CHECKING:
    locale: Locale

# 品牌资产包优先，实例 assets/ 可覆盖。2 处均未提供时为 None，此时不内嵌 Logo。
LOGO_PATH = find_brand_asset("akaribot_logo.png")


def _default_locale() -> Locale:
    if "locale" in globals():
        return globals()["locale"]
    return Locale(BaseConfig.default_locale)


DirectSender = Callable[[object, Chainable], Awaitable[None]]


def email_report_enabled() -> bool:
    """检查邮件报告是否启用。"""
    return bool(SMTPConfig.enable_email_report and SMTPConfig.smtp_host and SMTPConfig.smtp_recipients)


def _report_footer(issue_url: str) -> str:
    return _default_locale().t("smtp.report.footer", issue_url=issue_url)


def _report_footer_html(issue_url: str) -> str:
    footer = _report_footer(issue_url)
    if not issue_url:
        return footer
    return footer.replace(issue_url, f'<a href="{issue_url}">{issue_url}</a>')


def _build_email_html(body: str, footer: str) -> str:
    return f"""
    <html>
      <body>
        <div>{body.replace(chr(10), "<br>")}</div>
        <div style="margin-top:24px">
          <img src="cid:akaribot_logo" height="64" alt="AkariBot Logo"><br>
          <span>{safe_strftime(core_now(), _default_locale().t_str("{I18N:time.date.format} {I18N:time.time.format}"))}</span>
        </div>
        <div style="margin-top:20px;font-size:12px;color:#808080">{footer}</div>
      </body>
    </html>
    """


def send_email(subject: str, body: str, timeout: float | None = None) -> None:
    """发送邮件报告。"""
    emailmsg = EmailMessage()

    emailmsg["Date"] = format_datetime(datetime.now(UTC), usegmt=True)
    emailmsg["Subject"] = subject
    emailmsg["From"] = SMTPConfig.smtp_sender or SMTPConfig.smtp_username
    emailmsg["To"] = ", ".join(SMTPConfig.smtp_recipients)

    issue_url = CoreConfig.issue_url
    if issue_url:
        emailmsg["List-Unsubscribe"] = f"<{issue_url}>"

    emailmsg.set_content(f"{body}\n\n{_report_footer(issue_url)}")
    emailmsg.add_alternative(_build_email_html(body, _report_footer_html(issue_url)), subtype="html")

    # 品牌资产缺失时跳过内嵌 Logo，仍正常发送邮件正文。
    if LOGO_PATH is not None and LOGO_PATH.is_file():
        with LOGO_PATH.open("rb") as fp:
            logo_data = fp.read()

        parts = cast(list[EmailMessage], emailmsg.get_payload())
        html_part = parts[-1]
        html_part.add_related(logo_data, maintype="image", subtype="png", cid="<akaribot_logo>")

    smtp_kwargs: dict[str, Any] = {} if timeout is None else {"timeout": timeout}
    if SMTPConfig.smtp_ssl:
        with smtplib.SMTP_SSL(SMTPConfig.smtp_host, int(SMTPConfig.smtp_port), **smtp_kwargs) as server:
            if SMTPConfig.smtp_username:
                server.login(SMTPConfig.smtp_username, SMTPSecretConfig.smtp_password)
            server.send_message(emailmsg)
        return

    with smtplib.SMTP(SMTPConfig.smtp_host, int(SMTPConfig.smtp_port), **smtp_kwargs) as server:
        server.ehlo()
        if SMTPConfig.smtp_starttls:
            server.starttls()
        if SMTPConfig.smtp_username:
            server.login(SMTPConfig.smtp_username, SMTPSecretConfig.smtp_password)

        server.send_message(emailmsg)


async def send_report(
    message: str | list[MessageElement] | MessageElement | MessageChain,
    subject: str,
    body: str | None = None,
    direct_sender: DirectSender | None = None,
    targets: list | None = None,
) -> None:
    """将报告发送至 SMTP 邮件或配置的上报场景。"""
    if email_report_enabled():
        current_locale = _default_locale()
        subject = f"[AkariBot] {current_locale.t_str(subject)}"
        if body is None:
            body = MessageChain.assign(message).as_sendable(enable_markdown=False).to_str()
        body = current_locale.t_str(body)
        try:
            await asyncio.to_thread(send_email, subject, body)
        except Exception:
            Logger.exception("Failed to send report email: ")
        else:
            return

    targets = CoreConfig.report_targets if targets is None else targets
    if not targets:
        return

    bot = get_bot()
    sender = direct_sender or (
        lambda target, report: bot.send_direct_message(target, report, disable_secret_check=True)
    )
    for target in await bot.pick_channel_heads(await bot.fetch_union_target_list(targets)):
        await sender(target, message)


def __getattr__(name: str):
    if name == "locale":
        return Locale(BaseConfig.default_locale)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = ["email_report_enabled", "send_email", "send_report"]
