from typing import Annotated

from akaribot.core.builtins.bot import Bot
from akaribot.core.builtins.message.internal import I18NContext, Plain
from akaribot.core.component import module
from akaribot.core.constants.exceptions import NoReportException
from akaribot.core.types import Param

echo = module("echo", required_superuser=True, base=True)


@echo.command()
async def _(msg: Bot.MessageSession):
    dis = await msg.wait_next_message(I18NContext("core.message.echo.prompt"), delete=True, append_instruction=False)
    if dis:
        try:
            dis = dis.as_display()
            await msg.finish(Plain(dis, allow_parse=False))
        except Exception as e:
            raise NoReportException(str(e))


@echo.command("[<display_msg>] {{I18N:core.help.echo}}")
async def _(msg: Bot.MessageSession, dis: Annotated[str | None, Param("<display_msg>")] = None):
    try:
        await msg.finish(Plain(dis, allow_parse=False))
    except Exception as e:
        raise NoReportException(str(e))
