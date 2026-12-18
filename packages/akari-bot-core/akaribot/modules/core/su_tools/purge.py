import asyncio
import shutil

from akaribot.core.builtins.bot import Bot
from akaribot.core.builtins.message.internal import I18NContext
from akaribot.core.config.base import CoreConfig
from akaribot.core.component import module
from akaribot.core.constants.path import cache_path
from akaribot.core.scheduler import CronTrigger

purge = module("purge", required_superuser=True, base=True)


def _purge_cache_if_nonempty() -> bool:
    if cache_path.exists():
        if any(cache_path.iterdir()):
            shutil.rmtree(cache_path)
            cache_path.mkdir(parents=True, exist_ok=True)
            return True
        return False
    cache_path.mkdir(parents=True, exist_ok=True)
    return False


def _purge_cache_all() -> None:
    if cache_path.exists():
        shutil.rmtree(cache_path)
    cache_path.mkdir(parents=True, exist_ok=True)


@purge.command("{{I18N:core.help.purge}}")
async def _(msg: Bot.MessageSession):
    if await asyncio.to_thread(_purge_cache_if_nonempty):
        await msg.finish(I18NContext("core.message.purge.success"))
    else:
        await msg.finish(I18NContext("core.message.purge.empty"))


@purge.schedule(CronTrigger.from_crontab(CoreConfig.auto_purge_crontab))
async def _():
    await asyncio.to_thread(_purge_cache_all)
