"""消息会话的权限判定与本地化时间、数字格式化 Mixin。"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING

from akari_bot_i18n.i18n import safe_strftime

from akaribot.core.utils.func import is_int

if TYPE_CHECKING:
    from akaribot.core.builtins.session.info import SessionInfo
    from .internal import MessageSession


class SessionFormattingMixin:
    """超级用户与场景权限判定、时间格式化及数字缩写格式化 Mixin。"""

    __slots__ = ()

    if TYPE_CHECKING:
        session_info: SessionInfo

    def check_super_user(self: MessageSession) -> bool:
        """检查消息用户是否为超级用户。

        :return: 若发送者为超级用户则返回 True，否则返回 False。
        """
        sender_union_info = self.session_info.sender_union_info
        return bool(sender_union_info and sender_union_info.superuser)

    async def check_permission(self: MessageSession) -> bool:
        """检查消息用户在场景内的权限。

        :return: 若发送者具有管理员权限则返回 True，否则返回 False。
        """
        sender_union_id = self.session_info.sender_union_id
        sender_union_info = self.session_info.sender_union_info
        custom_admins = self.session_info.custom_admins or []
        if (sender_union_id is not None and sender_union_id in custom_admins) or (
            sender_union_info is not None and sender_union_info.superuser
        ):
            return True
        return await self.check_native_permission()

    def format_time(
        self: MessageSession,
        timestamp: float,
        date: bool = True,
        simple: bool = False,
        time: bool = True,
        seconds: bool = True,
        timezone: bool = True,
    ) -> str:
        """将时间戳转换为可读的时间格式。

        :param timestamp: UTC 时间戳。
        :param date: 是否显示日期，默认为 True。
        :param simple: 是否以简单格式显示日期，默认为 False。
        :param time: 是否显示时间，默认为 True。
        :param seconds: 是否显示秒，默认为 True。
        :param timezone: 是否显示时区，默认为 True。
        :return: 格式化后的时间字符串。
        """
        ftime_template = []
        if date:
            if simple:
                ftime_template.append(self.session_info.locale.t("time.date.simple.format"))
            else:
                ftime_template.append(self.session_info.locale.t("time.date.format"))
        if time:
            if seconds:
                ftime_template.append(self.session_info.locale.t("time.time.format"))
            else:
                ftime_template.append(self.session_info.locale.t("time.time.nosec.format"))
        tz_label = self.session_info.display_tz_label
        if timezone:
            ftime_template.append("(UTC)" if tz_label == "+0" else f"(UTC{tz_label})")
        return safe_strftime(
            datetime.fromtimestamp(timestamp, UTC).astimezone(self.session_info.display_tz),
            " ".join(ftime_template),
        )

    def format_num(self: MessageSession, number: Decimal | int | str, precision: int = 0) -> str:
        """格式化数字为本地化的表示。

        根据地区设置本地化数字格式，包括数字分隔符和单位符号的翻译。
        支持按量级自动缩写大数字（例如将 1000000 格式化为 100 万或 1M）。

        :param number: 要格式化的数字。
        :param precision: 保留的小数位数，默认为 0。
        :return: 本地化格式的数字字符串。

        示例：

        ```python
            > session.format_num(1000000, precision=1)  # 中文：'100.0 万'
            > session.format_num(1000000, precision=1)  # 英文：'1.0M'
        ```
        """

        def _get_cjk_unit(value: Decimal) -> tuple[int, Decimal] | None:
            # 中日韩数字单位，包括万（10^4）、亿（10^8）与兆（10^12）。
            if value >= Decimal("1e12"):
                return 3, Decimal("1e12")
            if value >= Decimal("1e8"):
                return 2, Decimal("1e8")
            if value >= Decimal("1e4"):
                return 1, Decimal("1e4")
            return None

        def _get_unit(value: Decimal) -> tuple[int, Decimal] | None:
            # 英文数字单位，包括 k（10^3）、M（10^6）与 G（10^9）。
            if value >= Decimal("1e9"):
                return 3, Decimal("1e9")
            if value >= Decimal("1e6"):
                return 2, Decimal("1e6")
            if value >= Decimal("1e3"):
                return 1, Decimal("1e3")
            return None

        def _fmt_num(value: Decimal, digits: int) -> str:
            value = value.quantize(Decimal(f"1.{'0' * digits}"), rounding=ROUND_HALF_UP)
            num_str = f"{value:.{digits}f}".rstrip("0").rstrip(".")
            return num_str if digits > 0 else str(int(value))

        if is_int(number):
            number = int(number)
        else:
            return str(number)

        if self.session_info.locale.locale in ["ja_jp", "ko_kr", "zh_cn", "zh_tw"]:
            unit_info = _get_cjk_unit(Decimal(number))
        else:
            unit_info = _get_unit(Decimal(number))

        if not unit_info:
            return str(number)

        unit, scale = unit_info
        fmted_num = _fmt_num(number / scale, precision)
        return self.session_info.locale.t_str(f"{fmted_num} {{I18N:i18n.unit.{unit}}}", locale_failed_prompt=True)
