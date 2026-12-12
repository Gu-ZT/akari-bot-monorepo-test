import asyncio

from tortoise.transactions import in_transaction

from akaribot.assets.emotes import emotes_dir
from akaribot.core.api import (
    Bot,
    ButtonFrame,
    I18NContext,
    Image,
    Mention,
    EventInfo,
    command_prefix,
    module,
    CoreConfig,
    SenderUnionInfo,
    TargetUnionInfo,
    union_mutation,
    Logger,
    RpcError,
    arrange_buttons,
    SecureRandom,
)
from akaribot.modules.captcha.database.models import CaptchaChallenge, CaptchaTrust
from akaribot.modules.captcha.service import (
    get_origin_session,
    new_token,
    notify_origin,
    trust_challenge,
    verification_id,
)

CAPTCHA_MUTE_SECONDS = 30 * 24 * 60 * 60
CAPTCHA_EMOTE_ANSWER_OFFSET = 101
CAPTCHA_EMOTE_DIR = emotes_dir() / "captcha_held"
CAPTCHA_EMOTES = tuple(sorted(path.stem for path in CAPTCHA_EMOTE_DIR.glob("*.gif")))
CAPTCHA_BUTTON_ROWS = 5
CAPTCHA_BUTTONS_PER_ROW = 3
CAPTCHA_CHOICE_COUNT = CAPTCHA_BUTTON_ROWS * CAPTCHA_BUTTONS_PER_ROW

captcha = module(
    "captcha",
    desc="{I18N:captcha.help.desc}",
    event=True,
    available_for=("QQBot", "QQBot|Group"),
    required_bot_permissions=(
        "can_send_messages",
        "can_send_proactive_messages",
        "can_manage_members",
        "can_restrict_members",
    ),
)


def make_choices(answer: int) -> list[int]:
    """生成包含正确答案的 20 个不重复数字。"""
    choices = {answer}
    while len(choices) < CAPTCHA_CHOICE_COUNT:
        choices.add(SecureRandom.randint(1, 100))
    values = list(choices)
    SecureRandom.shuffle(values)
    return values


def make_emote_choices(answer: int) -> list[int]:
    """生成包含正确答案的 20 个不重复表情资源编号。"""
    if len(CAPTCHA_EMOTES) < CAPTCHA_CHOICE_COUNT:
        raise ValueError(f"At least {CAPTCHA_CHOICE_COUNT} captcha emotes are required.")
    choices = {answer}
    maximum = CAPTCHA_EMOTE_ANSWER_OFFSET + len(CAPTCHA_EMOTES) - 1
    while len(choices) < CAPTCHA_CHOICE_COUNT:
        choices.add(SecureRandom.randint(CAPTCHA_EMOTE_ANSWER_OFFSET, maximum))
    values = list(choices)
    SecureRandom.shuffle(values)
    return values


def captcha_emote_name(answer: int) -> str | None:
    index = answer - CAPTCHA_EMOTE_ANSWER_OFFSET
    if 0 <= index < len(CAPTCHA_EMOTES):
        return CAPTCHA_EMOTES[index]
    return None


async def _release_restriction_after_delivery_failure(
    session: Bot.MessageSession,
    challenge: CaptchaChallenge,
) -> bool:
    # 先记录为活跃失败状态，确保若解禁调用抛出异常、取消或进程在结果写入数据库前退出，Union 删除与
    # 解绑逻辑仍会保留该条真实平台限制的所属记录，受限成员不会停留在无引用状态。
    challenge.status = "failed"
    await challenge.save(update_fields=["status"])
    try:
        await session.unrestrict_member(challenge.sender_id, wait=True)
    except asyncio.CancelledError:
        raise
    except Exception:
        Logger.exception(f"Failed to release captcha restriction for {challenge.sender_id}: ")
        return False

    # 仅当平台明确确认解禁成功后，才将记录调整为无需外部清理的常规错误。
    challenge.status = "error"
    await challenge.save(update_fields=["status"])
    return True


@captcha.event("member_left", available_for="QQBot|Group")
async def member_left(event: EventInfo):
    async with union_mutation():
        async with in_transaction("default") as connection:
            # 解绑与事件可能并发。锁内按平台 ID 重新解析，确保清理的是成员当前所属的 Union。
            # Challenge 与 Trust 必须同时删除，避免后续步骤异常导致残留无法再通过退群事件清理的不一致状态。
            # 事务内仅有一条连接，避免 EventInfo.refresh_info() 通过 gather 并发占用该连接。
            target = await TargetUnionInfo.resolve_union(event.target_id, create=False)
            sender = await SenderUnionInfo.resolve_union(event.sender_id, create=False)
            if not target:
                raise ValueError(f"TargetUnionInfo not found for target_id: {event.target_id}")
            if not sender:
                return
            event.target_union_info = target
            event.target_union_id = target.union_id
            event.sender_union_info = sender
            event.sender_union_id = sender.union_id
            await (
                CaptchaChallenge.filter(
                    target_union_id=event.target_union_id,
                    sender_union_id=event.sender_union_id,
                )
                .using_db(connection)
                .delete()
            )
            await (
                CaptchaTrust.filter(
                    target_union_id=event.target_union_id,
                    sender_union_id=event.sender_union_id,
                )
                .using_db(connection)
                .delete()
            )


@captcha.event("member_joined", available_for="QQBot|Group")
async def member_joined(event: EventInfo):
    # 仅将 Union 重新解析与 challenge 创建/重置置于 mutation 锁内，避免解绑插入其间；
    # 平台禁言与发送消息等网络操作放锁外执行，防止阻塞其他 Union 管理操作。
    async with union_mutation():
        await event.refresh_info()
        challenge_id = verification_id(event.target_union_id, event.sender_union_id)

        if await CaptchaTrust.exists(
            target_union_id=event.target_union_id,
            sender_union_id=event.sender_union_id,
        ):
            return

        existing = await (
            CaptchaChallenge.filter(
                target_union_id=event.target_union_id,
                sender_union_id=event.sender_union_id,
            )
            .order_by("-updated_at")
            .first()
        )
        if existing and existing.status in {"pending", "failed", "verified"}:
            return

        target_data = (event.target_union_info.target_data or {}) if event.target_union_info else {}
        use_emote = CoreConfig.use_emote and target_data.get("use_emote", True)
        if use_emote and len(CAPTCHA_EMOTES) >= CAPTCHA_CHOICE_COUNT:
            answer = CAPTCHA_EMOTE_ANSWER_OFFSET + SecureRandom.randint(0, len(CAPTCHA_EMOTES) - 1)
            choices = make_emote_choices(answer)
        else:
            if use_emote:
                Logger.warning(
                    f"Captcha emote mode requires at least {CAPTCHA_CHOICE_COUNT} GIF resources in {CAPTCHA_EMOTE_DIR}."
                )
            answer = SecureRandom.randint(1, 100)
            choices = make_choices(answer)
        defaults = {
            "target_union_id": event.target_union_id,
            "sender_union_id": event.sender_union_id,
            "target_id": event.target_id,
            "sender_id": event.sender_id,
            "token": new_token(),
            "answer": answer,
            "choices": choices,
            "status": "preparing",
            "verified_at": None,
        }
        if existing and existing.status == "preparing":
            challenge = existing
            if len(challenge.choices) != CAPTCHA_CHOICE_COUNT:
                update_fields = ["choices"]
                if captcha_emote_name(challenge.answer) and len(CAPTCHA_EMOTES) >= CAPTCHA_CHOICE_COUNT:
                    challenge.choices = make_emote_choices(challenge.answer)
                else:
                    if captcha_emote_name(challenge.answer):
                        challenge.answer = SecureRandom.randint(1, 100)
                        update_fields.append("answer")
                    challenge.choices = make_choices(challenge.answer)
                await challenge.save(update_fields=update_fields)
        elif existing:
            for key, value in defaults.items():
                setattr(existing, key, value)
            challenge = existing
            await challenge.save(update_fields=list(defaults))
        else:
            challenge, created = await CaptchaChallenge.get_or_create(challenge_id=challenge_id, defaults=defaults)
            if not created:
                return

    fetched = await Bot.fetch_target(event.target_id, sender_id=event.sender_id, create=False)
    if not fetched:
        challenge.status = "error"
        await challenge.save(update_fields=["status"])
        return

    session = await Bot.FetchedMessageSession.from_session_info(fetched)
    try:
        await session.restrict_member(event.sender_id, CAPTCHA_MUTE_SECONDS, wait=True)
    except RpcError:
        # RPC 调用失败（尤其是超时）不能证明平台未执行禁言，保留限制记录以便后续清理。
        challenge.status = "failed"
        await challenge.save(update_fields=["status"])
        await session.send_message(I18NContext("captcha.message.permission_error"), quote=False)
        return

    prefix = event.prefixes[0]
    command = f"{prefix}captcha token {challenge.token}"
    private_command = f"{command_prefix[0]}captcha token {challenge.token}"
    emote_name = captcha_emote_name(challenge.answer)
    if emote_name:
        locale = session.session_info.locale
        buttons = [
            (locale.t(f"captcha.emote.{captcha_emote_name(choice)}"), f"{command} {choice}")
            for choice in challenge.choices
        ]
        support_markdown = session.session_info.support_markdown
        session.session_info.support_markdown = False
        try:
            image_sent = await session.send_message(Image(CAPTCHA_EMOTE_DIR / f"{emote_name}.gif"), quote=False)
        finally:
            session.session_info.support_markdown = support_markdown
        if not image_sent.message_id:
            Logger.warning(f"Failed to send verification emote in {event.target_id}.")
            await _release_restriction_after_delivery_failure(session, challenge)
            return
        message = [
            Mention(event.sender_id),
            I18NContext("captcha.message.emote_welcome"),
            I18NContext(
                "captcha.message.emote_challenge",
                bot_name=session.session_info.bot_name,
                command=private_command,
            ),
            ButtonFrame(arrange_buttons(buttons, per_row=CAPTCHA_BUTTONS_PER_ROW, small=False)),
        ]
    else:
        buttons = [(str(choice), f"{command} {choice}") for choice in challenge.choices]
        message = [
            Mention(event.sender_id),
            I18NContext("captcha.message.challenge", answer=challenge.answer, command=private_command),
            ButtonFrame(arrange_buttons(buttons, per_row=CAPTCHA_BUTTONS_PER_ROW, small=False)),
        ]
    sent = await session.send_message(message, quote=False)
    if sent.message_id:
        challenge.status = "pending"
        await challenge.save(update_fields=["status"])
        return

    Logger.warning(f"Failed to send verification challenge in {event.target_id}.")
    await _release_restriction_after_delivery_failure(session, challenge)


@captcha.command(
    "token <token> [<answer>] {{I18N:captcha.help.token}}",
    available_for="QQBot",
    available_without_enable=True,
)
async def _(msg: Bot.MessageSession, token: str, answer: int | None = None):
    challenge = await CaptchaChallenge.get_or_none(token=token)
    if not challenge:
        await msg.finish(I18NContext("token.message.invalid"))
    if challenge.sender_union_id != msg.session_info.sender_union_id:
        await msg.finish(I18NContext("token.message.wrong_user"))
    if challenge.status == "failed":
        await msg.finish(I18NContext("token.message.failed"))
    if challenge.status == "verified":
        await msg.finish(I18NContext("token.message.verified"))
    if challenge.status != "pending":
        await msg.finish(I18NContext("token.message.unavailable"))

    if answer is not None and answer != challenge.answer:
        # 仅允许仍处于 pending 的请求写入失败状态。另一个正确请求可能已在本次查询后完成验证，
        # 旧实例不得将 verified 状态覆盖为 failed，导致出现“已有 Trust 但挑战仍活跃”的矛盾状态。
        updated = await CaptchaChallenge.filter(challenge_id=challenge.challenge_id, status="pending").update(
            status="failed"
        )
        if not updated:
            fresh = await CaptchaChallenge.get_or_none(challenge_id=challenge.challenge_id)
            if not fresh:
                await msg.finish(I18NContext("token.message.invalid"))
            if fresh.status == "verified":
                await msg.finish(I18NContext("token.message.verified"))
            if fresh.status == "failed":
                await msg.finish(I18NContext("token.message.failed"))
            await msg.finish(I18NContext("token.message.unavailable"))
        challenge.status = "failed"
        await notify_origin(challenge, "captcha.message.failed")
        await msg.finish(I18NContext("token.message.incorrect"))

    origin = await get_origin_session(challenge)
    if not origin:
        await msg.finish(I18NContext("token.message.unavailable"))
    try:
        await origin.unrestrict_member(challenge.sender_id, wait=True)
    except RpcError:
        await msg.finish(I18NContext("token.message.unrestrict_failed"))

    if not await trust_challenge(challenge):
        await msg.finish(I18NContext("token.message.unavailable"))
    if msg.session_info.target_id != challenge.target_id:
        await notify_origin(challenge, "captcha.message.success")
    await msg.finish(I18NContext("token.message.success"))
