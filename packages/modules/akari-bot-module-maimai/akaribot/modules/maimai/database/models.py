from tortoise import fields
from tortoise.transactions import in_transaction

from akaribot.core.api import DBModel, SenderUnionInfo, UNION_SCOPE_SENDER, union_mutation

table_prefix = "module_maimai_"


class DivingProberBindInfo(DBModel):
    """
    maimai 水鱼绑定信息数据表。

    :param union_id: 用户 Union ID。
    :param username: 用户名。
    :param refresh_token: 该用户的水鱼账号 refresh token。
    :param subject: 水鱼用户 ID，即令牌响应中的 `sub`。
    """

    union_scope = UNION_SCOPE_SENDER
    union_id = fields.CharField(max_length=512, primary_key=True)
    username = fields.CharField(max_length=512, default="")
    refresh_token = fields.CharField(max_length=1024, null=True)
    subject = fields.CharField(max_length=512, null=True)

    class Meta(DBModel.Meta):
        abstract = False
        table = f"{table_prefix}diving_prober_bind_info"

    @classmethod
    async def set_bind_info(
        cls,
        union_id: str,
        username: str,
        refresh_token: str | None = None,
        subject: str | None = None,
    ):
        async with union_mutation():
            async with in_transaction("default") as connection:
                current = await (
                    SenderUnionInfo.filter(union_id=union_id).using_db(connection).select_for_update().first()
                )
                if not current:
                    return False
                defaults = {"username": username}
                # 未提供令牌时保留数据库中已有令牌，避免其他更新路径将其清空。
                if refresh_token is not None:
                    defaults["refresh_token"] = refresh_token
                if subject is not None:
                    defaults["subject"] = subject
                await cls.update_or_create(
                    union_id=union_id,
                    defaults=defaults,
                    using_db=connection,
                )
                return True

    @classmethod
    async def update_refresh_token(cls, union_id: str, refresh_token: str, subject: str | None = None):
        """更新数据库中轮换后的 refresh token。

        :param union_id: 用户 Union ID。
        :param refresh_token: 新签发的 refresh token。
        :param subject: 水鱼用户 ID，仅在响应中包含时更新。
        """
        defaults = {"refresh_token": refresh_token}
        if subject is not None:
            defaults["subject"] = subject
        return await cls.filter(union_id=union_id).update(**defaults)

    @classmethod
    async def remove_bind_info(cls, union_id):
        async with union_mutation():
            async with in_transaction("default") as connection:
                current = await (
                    SenderUnionInfo.filter(union_id=union_id).using_db(connection).select_for_update().first()
                )
                if not current:
                    return False
                await cls.filter(union_id=union_id).using_db(connection).delete()
                return True


class LxnsProberBindInfo(DBModel):
    """maimai 落雪绑定信息数据表。

    :param union_id: 用户 Union ID。
    :param refresh_token: 该用户的落雪账号 refresh token，仅在 OAuth 授权后存在。
    """

    union_scope = UNION_SCOPE_SENDER
    union_id = fields.CharField(max_length=512, primary_key=True)
    refresh_token = fields.CharField(max_length=1024, null=True)

    class Meta(DBModel.Meta):
        abstract = False
        table = f"{table_prefix}lxns_prober_bind_info"

    @classmethod
    async def set_bind_info(
        cls,
        union_id: str,
        refresh_token: str | None = None,
    ):
        async with union_mutation():
            async with in_transaction("default") as connection:
                current = await (
                    SenderUnionInfo.filter(union_id=union_id).using_db(connection).select_for_update().first()
                )
                if not current:
                    return False
                # 未提供令牌时无可写入字段，直接返回以保留已有令牌。
                if refresh_token is None:
                    return True
                await cls.update_or_create(
                    union_id=union_id,
                    defaults={"refresh_token": refresh_token},
                    using_db=connection,
                )
                return True

    @classmethod
    async def update_refresh_token(cls, union_id: str, refresh_token: str):
        """更新数据库中轮换后的 refresh token。

        :param union_id: 用户 Union ID。
        :param refresh_token: 新签发的 refresh token。
        """
        return await cls.filter(union_id=union_id).update(refresh_token=refresh_token)

    @classmethod
    async def remove_bind_info(cls, union_id):
        async with union_mutation():
            async with in_transaction("default") as connection:
                current = await (
                    SenderUnionInfo.filter(union_id=union_id).using_db(connection).select_for_update().first()
                )
                if not current:
                    return False
                await cls.filter(union_id=union_id).using_db(connection).delete()
                return True
