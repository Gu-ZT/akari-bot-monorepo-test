from typing import Literal, Self, TYPE_CHECKING, overload

from tortoise.models import Model
from tortoise.transactions import in_transaction

from akaribot.core.exports import exports

if TYPE_CHECKING:
    from akaribot.core.builtins.bot import Bot


def extract_session_id(value, attr: str) -> str | None:
    """从字符串或会话对象中提取平台 ID。

    :param value: ID 字符串或 MessageSession / FetchedMessageSession 实例。
    :param attr: 要读取的 SessionInfo 属性名。
    """
    if isinstance(value, str):
        return value
    if ex := exports.get("Bot"):
        ex: "Bot"
        if isinstance(value, (ex.MessageSession, ex.FetchedMessageSession)):
            return getattr(value.session_info, attr)
    return None


class DBModel(Model):
    """Base model for all database models."""

    class Meta:
        abstract = True

    @overload
    @classmethod
    async def get_by_target_id(
        cls, target_id: "Bot.MessageSession | Bot.FetchedMessageSession | str", create: Literal[True] = True
    ) -> Self: ...

    @overload
    @classmethod
    async def get_by_target_id(
        cls, target_id: "Bot.MessageSession | Bot.FetchedMessageSession | str", create: bool
    ) -> Self | None: ...

    @classmethod
    async def get_by_target_id(
        cls, target_id: "Bot.MessageSession | Bot.FetchedMessageSession | str", create: bool = True
    ) -> Self | None:
        """Get a row of this module table by the platform target_id it belongs to.

        :param target_id: The target_id to search for.
        :param create: Whether to create a new model if it doesn't exist.
        :return: The model instance, or None. If create is True and the model doesn't exist, a new
            instance is created.
        """
        from .models import TargetUnionInfo, union_mutation

        t = extract_session_id(target_id, "target_id")
        if not t:
            raise ValueError(
                "target_id must be a str or a MessageSession/FetchedMessageSession instance, or exports are unavailable."
            )

        union = await TargetUnionInfo.resolve_union(t, create)
        if not union:
            return None
        if create:
            # resolve_union 返回至模块记录创建之前，其他进程可能已删除对应 Union。
            # 在 mutation 域内重新锁定核心记录，确保核心记录存在与模块记录创建归属于同一事务。
            async with union_mutation():
                async with in_transaction("default") as connection:
                    current = await (
                        TargetUnionInfo.filter(union_id=union.union_id).using_db(connection).select_for_update().first()
                    )
                    if not current:
                        return None
                    return (
                        await cls.get_or_create(
                            union_id=union.union_id,
                            using_db=connection,
                        )
                    )[0]
        return await cls.get_or_none(union_id=union.union_id)

    @overload
    @classmethod
    async def get_by_sender_id(
        cls, sender_id: "Bot.MessageSession | Bot.FetchedMessageSession | str", create: Literal[True] = True
    ) -> Self: ...

    @overload
    @classmethod
    async def get_by_sender_id(
        cls, sender_id: "Bot.MessageSession | Bot.FetchedMessageSession | str", create: bool
    ) -> Self | None: ...

    @classmethod
    async def get_by_sender_id(
        cls, sender_id: "Bot.MessageSession | Bot.FetchedMessageSession | str", create: bool = True
    ) -> Self | None:
        """Get a row of this module table by the platform sender_id it belongs to.

        :param sender_id: The sender_id to search for.
        :param create: Whether to create a new model if it doesn't exist.
        :return: The model instance, or None. If create is True and the model doesn't exist, a new
            instance is created.
        """
        from .models import SenderUnionInfo, union_mutation

        t = extract_session_id(sender_id, "sender_id")
        if not t:
            raise ValueError(
                "sender_id must be a str or a MessageSession/FetchedMessageSession instance, or exports are unavailable."
            )

        union = await SenderUnionInfo.resolve_union(t, create)
        if not union:
            return None
        if create:
            async with union_mutation():
                async with in_transaction("default") as connection:
                    current = await (
                        SenderUnionInfo.filter(union_id=union.union_id).using_db(connection).select_for_update().first()
                    )
                    if not current:
                        return None
                    return (
                        await cls.get_or_create(
                            union_id=union.union_id,
                            using_db=connection,
                        )
                    )[0]
        return await cls.get_or_none(union_id=union.union_id)
