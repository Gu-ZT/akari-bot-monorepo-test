"""Discord 按钮点击回调处理。"""

from typing import cast

import discord
from attrs import define

from akaribot.adapters.discord.buttons import disable_selected_button
from akaribot.adapters.discord.client import discord_bot, ensure_client_initialized
from akaribot.adapters.discord.info import client_name, sender_prefix, target_channel_prefix, target_dm_channel_prefix
from akaribot.core.api import Bot, MessageChain, Plain, SessionInfo, BaseConfig, Locale, Logger
from akaribot.core.api.adapters import ButtonConsumeStatus, consume_button, normalize_button_payload

_BUTTON_ERROR_KEYS = {
    ButtonConsumeStatus.INVALID: "message.button.invalid",
    ButtonConsumeStatus.EXPIRED: "message.button.expired",
    ButtonConsumeStatus.FORBIDDEN: "message.button.forbidden",
    ButtonConsumeStatus.USED: "message.button.used",
}


@define(frozen=True)
class DiscordActionTextContext:
    """保留 Modal 交互发起者，并按需携带原消息引用。"""

    interaction: discord.Interaction
    message: discord.Message | None = None

    @property
    def channel(self):
        return self.interaction.channel

    @property
    def user(self):
        return self.interaction.user


def _get_bot_id() -> str:
    user = discord_bot.user
    if user is None:
        raise RuntimeError("Discord bot user is unavailable")
    return str(user.id)


async def handle_button_click(interaction: discord.Interaction, button: discord.ui.Button, ctx_slot: int = 0) -> None:
    """处理 Discord 按钮点击并重新进入消息流程。"""
    user = cast(discord.User, interaction.user)
    sender_id = f"{sender_prefix}|{user.id}"
    result = consume_button(button.custom_id or "", sender_id)
    if result.status is not ButtonConsumeStatus.SUCCESS:
        key = _BUTTON_ERROR_KEYS[result.status]
        await interaction.response.send_message(Locale(BaseConfig.default_locale).t(key), ephemeral=True)
        return

    if not interaction.response.is_done():
        await interaction.response.defer()

    if result.exhausted and button.view and disable_selected_button(button.view, button.custom_id or ""):
        try:
            await cast(discord.Message, interaction.message).edit(view=button.view)
        except Exception:
            Logger.exception("Failed to disable Discord button: ")

    target_from = (
        target_dm_channel_prefix if isinstance(interaction.channel, discord.DMChannel) else target_channel_prefix
    )
    message_id = str(cast(discord.Message, interaction.message).id)
    await ensure_client_initialized()
    session = await SessionInfo.assign(
        target_id=f"{target_from}|{cast(discord.abc.Snowflake, interaction.channel).id}",
        sender_id=sender_id,
        sender_name=user.name,
        target_from=target_from,
        is_private=target_from == target_dm_channel_prefix,
        sender_from=sender_prefix,
        client_name=client_name,
        message_id=message_id,
        reply_id=result.reply_id or message_id,
        messages=MessageChain.assign([Plain(normalize_button_payload(result.payload or ""))]),
        ctx_slot=ctx_slot,
        bot_id=_get_bot_id(),
    )
    await Bot.process_message(session, interaction)


async def handle_action_text_submit(
    interaction: discord.Interaction,
    command: str,
    reference: bool,
    origin_message: discord.Message | None,
    ctx_slot: int = 0,
) -> None:
    """将 Discord Modal 中编辑后的命令作为输入消息重新进入消息流程。"""
    if not interaction.response.is_done():
        await interaction.response.defer()

    target_from = (
        target_dm_channel_prefix if isinstance(interaction.channel, discord.DMChannel) else target_channel_prefix
    )
    origin_message_id = str(origin_message.id) if origin_message else None
    await ensure_client_initialized()
    user = cast(discord.User, interaction.user)
    session = await SessionInfo.assign(
        target_id=f"{target_from}|{cast(discord.abc.Snowflake, interaction.channel).id}",
        sender_id=f"{sender_prefix}|{user.id}",
        sender_name=user.name,
        target_from=target_from,
        is_private=target_from == target_dm_channel_prefix,
        sender_from=sender_prefix,
        client_name=client_name,
        message_id=str(interaction.id),
        reply_id=origin_message_id if reference else None,
        messages=MessageChain.assign([Plain(command)]),
        ctx_slot=ctx_slot,
        bot_id=_get_bot_id(),
    )
    await Bot.process_message(
        session,
        DiscordActionTextContext(interaction, origin_message if reference else None),
    )
