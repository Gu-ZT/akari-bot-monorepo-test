from akaribot.core.api import Bot, module
from .mcv import mcjv, mcbv

m = module(
    "mcv",
    alias={
        "mcbv": "mcv mcbv",
        "mcev": "mcv mcev",
    },
)


@m.command("{{I18N:mcv.help.mcv}}")
async def _(msg: Bot.MessageSession):
    await msg.finish(await mcjv(msg))


@m.command("mcbv {{I18N:mcv.help.mcbv}}")
async def _(msg: Bot.MessageSession):
    await msg.finish(await mcbv(msg))
