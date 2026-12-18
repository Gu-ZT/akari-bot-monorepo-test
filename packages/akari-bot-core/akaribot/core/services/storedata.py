from typing import TYPE_CHECKING

from tortoise.exceptions import DoesNotExist

from akaribot.core.builtins.bot.accessor import get_bot
from akaribot.core.database.models import StoredData

if TYPE_CHECKING:
    from akaribot.core.builtins.bot import Bot


async def get_stored_list(bot: type["Bot"] | str, name: str) -> list:
    """读取持久化列表。"""
    try:
        if isinstance(bot, get_bot()):
            bot = bot.Info.client_name
        stored_data = await StoredData.filter(stored_key=f"{bot}|{name}").first()
        if not stored_data:
            return []
        return stored_data.value
    except DoesNotExist:
        return []


async def update_stored_list(bot: type["Bot"] | str, name: str, value: list):
    """更新持久化列表。"""
    if isinstance(bot, get_bot()):
        bot = bot.Info.client_name
    await StoredData.update_or_create(defaults={"value": value}, stored_key=f"{bot}|{name}")


__all__ = ["get_stored_list", "update_stored_list"]
