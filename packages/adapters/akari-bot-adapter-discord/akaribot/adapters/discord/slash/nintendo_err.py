import discord

from akaribot.adapters.discord.client import discord_bot
from akaribot.adapters.discord.slash_parser import slash_parser


@discord_bot.slash_command(name="err", description="查询任天堂主机错误代码的详细信息")
@discord.option(name="errcode", description="错误代码")
async def _(ctx: discord.ApplicationContext, errcode: str):
    await slash_parser(ctx, errcode)
