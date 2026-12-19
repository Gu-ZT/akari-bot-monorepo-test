import asyncio
from typing import Annotated

from tortoise.transactions import in_transaction

from akaribot.assets.emotes import emotes_dir
from akaribot.core.api import (
    Bot,
    ButtonFrame,
    Choice,
    I18NContext,
    Image,
    IntervalTrigger,
    Mention,
    EventInfo,
    command_prefix,
    module,
    CoreConfig,
    SenderUnionInfo,
    TargetUnionInfo,
    union_mutation,
    Logger,
    arrange_buttons,
    SecureRandom,
)
from akaribot.modules.captcha.database.models import CaptchaChallenge, CaptchaTrust
from akaribot.modules.captcha.service import (
    CAPTCHA_DEFAULT_TIMEOUT_MINUTES,
    CAPTCHA_KICK_DELAY_SECONDS,
    CAPTCHA_KICK_KEY,
    CAPTCHA_TIMEOUT_KEY,
    CAPTCHA_TIMEOUT_MINUTES_MAX,
    CAPTCHA_TIMEOUT_MINUTES_MIN,
    KICK_FAILED,
    get_origin_session,
    kick_challenge_member,
    kick_enabled,
    new_token,
    notify_origin,
    process_pending_challenges,
    timeout_minutes,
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
    """生成包含正确答案的不重复数字选项列表，数量由 CAPTCHA_CHOICE_COUNT 指定。"""
    choices = {answer}
    while len(choices) < CAPTCHA_CHOICE_COUNT:
        choices.add(SecureRandom.randint(1, 100))
    values = list(choices)
    SecureRandom.shuffle(values)
    return values


def make_emote_choices(answer: int) -> list[int]:
    """生成包含正确答案的不重复表情资源编号列表，数量由 CAPTCHA_CHOICE_COUNT 指定。"""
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
    # 先记录为未完成的 failed 状态，确保解除禁止发言异常、任务取消或进程提前退出时，
    # Union 删除与解绑逻辑仍会保留该限制记录，避免受限成员失去记录引用。
    challenge.status = "failed"
    await challenge.save(update_fields=["status"])
    try:
        await session.unrestrict_member(challenge.sender_id, wait=True)
    except asyncio.CancelledError:
        raise
    except Exception:
        Logger.exception(f"Failed to release captcha restriction for {challenge.sender_id}: ")
        return False

    # 仅当平台明确确认已解除禁止发言后，才将记录调整为无需外部清理的常规错误。
    challenge.status = "error"
    await challenge.save(update_fields=["status"])
    return True


@captcha.event("member_left", available_for="QQBot|Group")
async def member_left(event: EventInfo):
    async with union_mutation():
        async with in_transaction("default") as connection:
            # 解绑与事件可能并发。锁内按平台 ID 重新解析，确保清理的是成员当前所属的 Union。
            # Challenge 与 Trust 必须同时删除。若中途异常，退出群聊事件不会再次触发，残留记录将无法清理。
            # 事务内仅有一条连接，避免 EventInfo.refresh_info() 通过 gather 并发占用该连接。
            if event.target_id is None or event.sender_id is None:
                return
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
    # 仅在 Union 变更锁内重新解析 Union 并创建或重置验证记录，防止并发解绑交错执行。
    # 禁止发言与发送消息等平台网络操作放在锁外执行，避免阻塞其他 Union 管理操作。
    async with union_mutation():
        await event.refresh_info()
        if (
            event.target_id is None
            or event.sender_id is None
            or event.target_union_id is None
            or event.sender_union_id is None
        ):
            return
        target_id = event.target_id
        sender_id = event.sender_id
        target_union_id = event.target_union_id
        sender_union_id = event.sender_union_id
        challenge_id = verification_id(target_union_id, sender_union_id)

        if await CaptchaTrust.exists(
            target_union_id=target_union_id,
            sender_union_id=sender_union_id,
        ):
            return

        existing = await (
            CaptchaChallenge.filter(
                target_union_id=target_union_id,
                sender_union_id=sender_union_id,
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
            "target_union_id": target_union_id,
            "sender_union_id": sender_union_id,
            "target_id": target_id,
            "sender_id": sender_id,
            "token": new_token(),
            "answer": answer,
            "choices": choices,
            "status": "preparing",
            "reminder_stage": 0,
            "verified_at": None,
        }
        if existing and existing.status == "preparing":
            challenge = existing
            update_fields = []
            if challenge.reminder_stage:
                # 复用的验证记录可能已发送过提醒，重新投递时将提醒阶段重置为 0。
                challenge.reminder_stage = 0
                update_fields.append("reminder_stage")
            if len(challenge.choices) != CAPTCHA_CHOICE_COUNT:
                update_fields.append("choices")
                if captcha_emote_name(challenge.answer) and len(CAPTCHA_EMOTES) >= CAPTCHA_CHOICE_COUNT:
                    challenge.choices = make_emote_choices(challenge.answer)
                else:
                    if captcha_emote_name(challenge.answer):
                        challenge.answer = SecureRandom.randint(1, 100)
                        update_fields.append("answer")
                    challenge.choices = make_choices(challenge.answer)
            if update_fields:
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

    fetched = await Bot.fetch_target(target_id, sender_id=sender_id, create=False)
    if not fetched:
        challenge.status = "error"
        await challenge.save(update_fields=["status"])
        return

    session = await Bot.FetchedMessageSession.from_session_info(fetched)
    try:
        await session.restrict_member(sender_id, CAPTCHA_MUTE_SECONDS, wait=True)
    except Exception:
        # 平台异常会按原始异常类型抛出至当前进程（例如机器人不是群管理员），因此捕获全部 Exception。
        # 超时同样无法证明禁止发言未生效，保留 failed 状态以便后续清理。
        challenge.status = "failed"
        await challenge.save(update_fields=["status"])
        try:
            await session.send_message(I18NContext("captcha.message.permission_error"), quote=False)
        except Exception:
            Logger.exception(f"Failed to report captcha permission error in {challenge.target_id}: ")
        return

    prefix = event.prefixes[0]
    command = f"{prefix}captcha token {challenge.token}"
    private_command = f"{command_prefix[0]}captcha token {challenge.token}"
    minutes = timeout_minutes(target_data)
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
            Logger.warning(f"Failed to send verification emote in {target_id}.")
            await _release_restriction_after_delivery_failure(session, challenge)
            return
        message = [
            Mention(sender_id),
            I18NContext("captcha.message.emote_welcome"),
            I18NContext(
                "captcha.message.emote_challenge",
                bot_name=session.session_info.bot_name,
                command=private_command,
                minutes=minutes,
            ),
            ButtonFrame(arrange_buttons(buttons, per_row=CAPTCHA_BUTTONS_PER_ROW, small=False)),
        ]
    else:
        buttons = [(str(choice), f"{command} {choice}") for choice in challenge.choices]
        message = [
            Mention(sender_id),
            I18NContext(
                "captcha.message.challenge",
                answer=challenge.answer,
                command=private_command,
                minutes=minutes,
            ),
            ButtonFrame(arrange_buttons(buttons, per_row=CAPTCHA_BUTTONS_PER_ROW, small=False)),
        ]
    sent = await session.send_message(message, quote=False)
    if sent.message_id:
        challenge.status = "pending"
        await challenge.save(update_fields=["status"])
        return

    Logger.warning(f"Failed to send verification challenge in {target_id}.")
    await _release_restriction_after_delivery_failure(session, challenge)


@captcha.command(
    "token <token> [<answer>] {{I18N:captcha.help.token}}",
    available_for="QQBot",
    available_without_enable=True,
)
async def token(msg: Bot.MessageSession, token: str, answer: int | None = None):
    challenge = await CaptchaChallenge.get_or_none(token=token)
    if not challenge:
        await msg.finish(I18NContext("token.message.invalid"))
    if challenge.sender_union_id != msg.session_info.sender_union_id:
        await msg.finish(I18NContext("token.message.wrong_user"))
    if challenge.status == "failed":
        await msg.finish(I18NContext("token.message.failed"))
    if challenge.status == "verified":
        await msg.finish(I18NContext("token.message.verified"))
    if challenge.status == "timeout":
        await msg.finish(I18NContext("token.message.timeout"))
    if challenge.status != "pending":
        await msg.finish(I18NContext("token.message.unavailable"))

    if answer is not None and answer != challenge.answer:
        # 仅允许 pending 状态的记录更新为失败。若正确请求刚完成验证，
        # 直接覆盖 verified 会产生“已信任但验证失败”的矛盾状态。
        updated = await CaptchaChallenge.filter(challenge_id=challenge.challenge_id, status="pending").update(
            status="failed"
        )
        if not updated:
            fresh = await CaptchaChallenge.get_or_none(challenge_id=challenge.challenge_id)
            if not fresh:
                await msg.finish(I18NContext("token.message.invalid"))
            if fresh.status == "verified":
                await msg.finish(I18NContext("token.message.verified"))
            if fresh.status == "timeout":
                await msg.finish(I18NContext("token.message.timeout"))
            if fresh.status == "failed":
                await msg.finish(I18NContext("token.message.failed"))
            await msg.finish(I18NContext("token.message.unavailable"))
        challenge.status = "failed"
        # 群成员管理权限无法预先查询，移出结果仅在实际尝试后确定。
        removing = await kick_enabled(challenge.target_union_id)
        # 在群内验证时当前会话即来源会话，仅发送命令回复，避免与来源群聊通知重复。
        other_target = msg.session_info.target_id != challenge.target_id
        if other_target:
            await notify_origin(challenge, "captcha.message.failed_kicked" if removing else "captcha.message.failed")
        try:
            await msg.send_message(
                I18NContext("token.message.incorrect_kicked" if removing else "token.message.incorrect"),
                quote=False,
            )
        except Exception:
            # 提示发送失败时仍继续移出，遵循管理员已启用的设置。
            Logger.exception("Failed to send captcha failure notice: ")
        if removing:
            # 等待成员收到提示后再移出，避免提示消息随成员被移出群聊而消失。
            await asyncio.sleep(CAPTCHA_KICK_DELAY_SECONDS)
            if await kick_challenge_member(challenge) == KICK_FAILED and other_target:
                await notify_origin(challenge, "captcha.message.failed_kick_failed")
        await msg.finish()

    origin = await get_origin_session(challenge)
    if not origin:
        await msg.finish(I18NContext("token.message.unavailable"))
    try:
        await origin.unrestrict_member(challenge.sender_id, wait=True)
    except Exception:
        # 平台异常会按原始异常类型抛出至当前进程，此处统一返回解除禁止发言失败的提示。
        await msg.finish(I18NContext("token.message.unrestrict_failed"))

    if not await trust_challenge(challenge):
        await msg.finish(I18NContext("token.message.unavailable"))
    if msg.session_info.target_id != challenge.target_id:
        await notify_origin(challenge, "captcha.message.success")
    await msg.finish(I18NContext("token.message.success"))


@captcha.command(
    "kick (true|false) {{I18N:captcha.help.kick}}",
    required_admin=True,
    available_for="QQBot|Group",
)
async def kick(msg: Bot.MessageSession, status: Annotated[bool, Choice()]):
    await msg.session_info.target_union_info.edit_target_data(CAPTCHA_KICK_KEY, status)
    await msg.finish(I18NContext("captcha.message.kick.enable" if status else "captcha.message.kick.disable"))


@captcha.command(
    "timeout [<minutes>] {{I18N:captcha.help.timeout}}",
    required_admin=True,
    available_for="QQBot|Group",
)
async def timeout(msg: Bot.MessageSession, minutes: int | None = None):
    target = msg.session_info.target_union_info
    if minutes is not None:
        if not CAPTCHA_TIMEOUT_MINUTES_MIN <= minutes <= CAPTCHA_TIMEOUT_MINUTES_MAX:
            await msg.finish(
                I18NContext(
                    "captcha.message.timeout.invalid",
                    min=CAPTCHA_TIMEOUT_MINUTES_MIN,
                    max=CAPTCHA_TIMEOUT_MINUTES_MAX,
                )
            )
            return
        # 与默认值一致时移除该键，避免场景数据中保留冗余覆盖值。
        await target.edit_target_data(
            CAPTCHA_TIMEOUT_KEY, None if minutes == CAPTCHA_DEFAULT_TIMEOUT_MINUTES else minutes
        )
        await msg.finish(I18NContext("captcha.message.timeout.set", minutes=minutes))
        return
    await msg.finish(I18NContext("captcha.message.timeout.current", minutes=timeout_minutes(target.target_data)))


@captcha.schedule(IntervalTrigger(seconds=60))
async def sweep_pending_challenges():
    await process_pending_challenges()
