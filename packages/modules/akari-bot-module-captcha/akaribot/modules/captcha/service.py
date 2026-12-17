import hashlib
from datetime import UTC, datetime

from tortoise.transactions import in_transaction

from akaribot.core.api import (
    Bot,
    I18NContext,
    Mention,
    SenderUnionInfo,
    TargetUnionInfo,
    union_mutation,
    Logger,
    SecureRandom,
)
from akaribot.modules.captcha.database.models import CaptchaChallenge, CaptchaTrust


def verification_id(target_union_id: str, sender_union_id: str) -> str:
    """为场景与用户组合生成固定主键。"""
    return hashlib.sha256(f"{target_union_id}\0{sender_union_id}".encode()).hexdigest()


async def get_origin_session(challenge: CaptchaChallenge):
    fetched = await Bot.fetch_target(challenge.target_id, sender_id=challenge.sender_id, create=False)
    if not fetched:
        return None
    return await Bot.FetchedMessageSession.from_session_info(fetched)


async def notify_origin(challenge: CaptchaChallenge, message_key: str) -> None:
    session = await get_origin_session(challenge)
    if session:
        await session.send_message([Mention(challenge.sender_id), I18NContext(message_key)], quote=False)


async def trust_challenge(challenge: CaptchaChallenge) -> bool:
    try:
        async with union_mutation():
            # 等待平台解除禁止发言期间，账号或场景可能解绑。锁内按平台 ID 重新解析并重新读取验证记录，
            # 避免旧 ORM 实例将信任记录写入旧 Union，或通过整行 save 撤销解绑 Hook 的重新关联。
            # Trust 与 Challenge 必须在同一事务中更新，以免中途失败留下“已信任但仍待验证”的状态。
            async with in_transaction("default"):
                fresh = await CaptchaChallenge.get_or_none(challenge_id=challenge.challenge_id)
                if not fresh or fresh.status != "pending":
                    return False
                # 事务内复用同一数据库连接，因此查询逐个 await 执行。
                target = await TargetUnionInfo.resolve_union(fresh.target_id, create=False)
                sender = await SenderUnionInfo.resolve_union(fresh.sender_id, create=False)
                if not target or not sender:
                    return False

                fresh.target_union_id = target.union_id
                fresh.sender_union_id = sender.union_id
                await CaptchaTrust.get_or_create(
                    trust_id=verification_id(target.union_id, sender.union_id),
                    defaults={
                        "target_union_id": target.union_id,
                        "sender_union_id": sender.union_id,
                    },
                )
                fresh.status = "verified"
                fresh.verified_at = datetime.now(UTC)
                await fresh.save(update_fields=["target_union_id", "sender_union_id", "status", "verified_at"])

        # 仅在事务提交后再更新调用方持有的实例，提交失败时保持可重试的初始状态。
        challenge.target_union_id = fresh.target_union_id
        challenge.sender_union_id = fresh.sender_union_id
        challenge.status = fresh.status
        challenge.verified_at = fresh.verified_at
        return True
    except Exception:
        Logger.exception(f"Failed to persist captcha trust for {challenge.challenge_id}: ")
        return False


def new_token() -> str:
    return SecureRandom.token_urlsafe(18)


__all__ = [
    "get_origin_session",
    "new_token",
    "notify_origin",
    "trust_challenge",
    "verification_id",
]
