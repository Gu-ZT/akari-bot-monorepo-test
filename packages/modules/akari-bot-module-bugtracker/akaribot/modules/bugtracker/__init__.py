import re

from akaribot.core.api import Bot, Url, I18NContext, module
from .bugtracker import bugtracker_get, make_screenshot

bug = module("bugtracker", alias="bug", regex=True)


async def query_bugtracker(msg: Bot.MessageSession, mojiraid: str):
    result = await bugtracker_get(msg, mojiraid)
    msg_list = [result[0]]
    if result[1]:
        msg_list.append(Url(result[1], trusted=True))
    await msg.send_message(msg_list)
    if result[1]:
        screenshot = await make_screenshot(result[1])
        if screenshot:
            await msg.send_message(screenshot)


@bug.command("<mojiraid> {{I18N:bugtracker.help}}")
async def _(msg: Bot.MessageSession, mojiraid: str):
    if mojiraid:
        q = re.match(r"(.*-\d*)", mojiraid)
        if q:
            await query_bugtracker(msg, mojiraid)
        else:
            await msg.finish(I18NContext("bugtracker.message.invalid_mojira_id"))


@bug.regex(
    r"^\s*(?:https://bugs\.mojang\.com/browse/[A-Z]+/issues/)?\[?((?:BDS|MCPE|MCD|MCL|MCLG|REALMS|MC|WEB)-\d+)\]?",
    mode="A",
    flags=re.I,
    desc="{I18N:bugtracker.help.regex.desc}",
)
async def _(msg: Bot.MessageSession):
    raw_matched = msg.matched_msg
    if not isinstance(raw_matched, tuple):
        return
    for title in raw_matched[:5]:
        if title != "":
            await query_bugtracker(msg, title)
