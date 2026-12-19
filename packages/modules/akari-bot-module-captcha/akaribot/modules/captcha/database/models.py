import hashlib
from typing import ClassVar

from tortoise import fields

from akaribot.core.api import DBModel, UNION_SCOPE_SENDER, UNION_SCOPE_TARGET


def _verification_id(target_union_id: str, sender_union_id: str) -> str:
    return hashlib.sha256(f"{target_union_id}\0{sender_union_id}".encode()).hexdigest()


class CaptchaTrust(DBModel):
    """按场景与用户 Union 隔离的入群验证信任记录。"""

    trust_id = fields.CharField(max_length=64, primary_key=True)
    target_union_id = fields.CharField(max_length=512, db_index=True)
    sender_union_id = fields.CharField(max_length=512, db_index=True)
    created_at = fields.DatetimeField(auto_now_add=True)

    class Meta(DBModel.Meta):
        abstract = False
        table = "module_captcha_trust"

    @classmethod
    async def migrate_union_reference(cls, scope: str, from_union: str, to_union: str) -> None:
        field = "sender_union_id" if scope == UNION_SCOPE_SENDER else "target_union_id"
        if scope not in {UNION_SCOPE_SENDER, UNION_SCOPE_TARGET}:
            return

        for trust in await cls.filter(**{field: from_union}):
            target_union_id = to_union if scope == UNION_SCOPE_TARGET else trust.target_union_id
            sender_union_id = to_union if scope == UNION_SCOPE_SENDER else trust.sender_union_id
            await cls.get_or_create(
                trust_id=_verification_id(target_union_id, sender_union_id),
                defaults={
                    "target_union_id": target_union_id,
                    "sender_union_id": sender_union_id,
                },
            )
            await trust.delete()

    @classmethod
    async def delete_union_reference(cls, scope: str, union_id: str) -> None:
        field = "sender_union_id" if scope == UNION_SCOPE_SENDER else "target_union_id"
        if scope in {UNION_SCOPE_SENDER, UNION_SCOPE_TARGET}:
            await cls.filter(**{field: union_id}).delete()


class CaptchaChallenge(DBModel):
    """入群验证记录及其用于执行平台操作的平台 ID 快照。"""

    challenge_id = fields.CharField(max_length=64, primary_key=True)
    target_union_id = fields.CharField(max_length=512, db_index=True)
    sender_union_id = fields.CharField(max_length=512, db_index=True)
    target_id = fields.CharField(max_length=512)
    sender_id = fields.CharField(max_length=512)
    token = fields.CharField(max_length=128, unique=True)
    answer = fields.IntField()
    choices = fields.JSONField(default=[])
    status = fields.CharField(max_length=32, default="preparing", db_index=True)
    # 已发送的提醒阶段（0 为未提醒，1、2、3 分别对应超时时长的 10%、50%、90%），用于避免重复提醒。
    reminder_stage = fields.IntField(default=0)
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)
    verified_at = fields.DatetimeField(null=True, default=None)

    class Meta(DBModel.Meta):
        abstract = False
        table = "module_captcha_challenge"

    # timeout 仍计入未完成状态。该状态下成员仍被禁止发言，删除或清理 Union 前必须先解除平台限制。
    ACTIVE_STATUSES: ClassVar[set[str]] = {"preparing", "pending", "failed", "timeout"}

    @classmethod
    async def validate_union_delete(cls, scope: str, union_id: str) -> str | None:
        field = "sender_union_id" if scope == UNION_SCOPE_SENDER else "target_union_id"
        if scope not in {UNION_SCOPE_SENDER, UNION_SCOPE_TARGET}:
            return None
        if await cls.filter(**{field: union_id, "status__in": cls.ACTIVE_STATUSES}).exists():
            return "active captcha challenge still requires platform restriction cleanup"
        return None

    @classmethod
    async def migrate_union_reference(cls, scope: str, from_union: str, to_union: str) -> None:
        field = "sender_union_id" if scope == UNION_SCOPE_SENDER else "target_union_id"
        if scope in {UNION_SCOPE_SENDER, UNION_SCOPE_TARGET}:
            # challenge_id 仅作为固定记录 ID 使用。迁移后可能有多条历史验证记录分配至同一组合，
            # 保留原主键可以避免冲突。新事件按 2 个 Union 字段查询，避免将主键视作组合哈希。
            await cls.filter(**{field: from_union}).update(**{field: to_union})

    @classmethod
    async def migrate_unbound_union_reference(
        cls,
        scope: str,
        platform_id: str,
        from_union: str,
        to_union: str,
    ) -> None:
        """将已解绑平台成员或场景的未完成验证记录重新关联至新 Union。"""
        if scope == UNION_SCOPE_SENDER:
            await cls.filter(
                sender_union_id=from_union,
                sender_id=platform_id,
                status__in=cls.ACTIVE_STATUSES,
            ).update(sender_union_id=to_union)
        elif scope == UNION_SCOPE_TARGET:
            await cls.filter(
                target_union_id=from_union,
                target_id=platform_id,
                status__in=cls.ACTIVE_STATUSES,
            ).update(target_union_id=to_union)

    @classmethod
    async def delete_union_reference(cls, scope: str, union_id: str) -> None:
        field = "sender_union_id" if scope == UNION_SCOPE_SENDER else "target_union_id"
        if scope in {UNION_SCOPE_SENDER, UNION_SCOPE_TARGET}:
            await cls.filter(**{field: union_id}).delete()


__all__ = ["CaptchaTrust", "CaptchaChallenge"]
