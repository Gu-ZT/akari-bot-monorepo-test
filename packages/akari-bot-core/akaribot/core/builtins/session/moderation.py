"""消息会话的成员管理、表态反应与平台接口调用 Mixin。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from deprecated import deprecated

from akaribot.core.builtins.session.bot_state import BotState
from akaribot.core.queue.contracts import PlatformAPI

if TYPE_CHECKING:
    from akaribot.core.builtins.session.info import SessionInfo
    from .internal import MessageSession


class SessionModerationMixin:
    """场景成员管理、表态反应与平台原生接口调用 Mixin。"""

    __slots__ = ()

    if TYPE_CHECKING:
        session_info: SessionInfo

    async def restrict_member(
        self: MessageSession,
        user_id: str | list[str],
        duration: int | None = None,
        reason: str | None = None,
        wait: bool = False,
    ):
        """禁止场景内成员发言，可能需要该场景的管理员权限。

        :param user_id: 用户 ID 或 ID 列表。
        :param duration: 禁止发言时长（单位为秒），为 None 时表示永久禁止发言。
        :param reason: 可选的原因说明。
        """
        operation = PlatformAPI.restrict_member if wait else PlatformAPI.restrict_member.submit
        return await operation(self.session_info, user_id, duration, reason)

    async def unrestrict_member(self: MessageSession, user_id: str | list[str], wait: bool = False):
        """解除场景成员的禁止发言状态，可能需要该场景的管理员权限。

        :param user_id: 用户 ID 或 ID 列表。
        """
        operation = PlatformAPI.unrestrict_member if wait else PlatformAPI.unrestrict_member.submit
        return await operation(self.session_info, user_id)

    async def kick_member(
        self: MessageSession,
        user_id: str | list[str],
        reason: str | None = None,
        wait: bool = False,
    ):
        """踢出场景成员，可能需要该场景的管理员权限。

        :param user_id: 用户 ID 或 ID 列表。
        :param reason: 踢出原因（可选）。
        :param wait: 是否等待平台返回执行结果。
        """
        operation = PlatformAPI.kick_member if wait else PlatformAPI.kick_member.submit
        return await operation(self.session_info, user_id, reason)

    async def ban_member(self: MessageSession, user_id: str | list[str], reason: str | None = None):
        """封禁场景成员，可能需要该场景的管理员权限。

        :param user_id: 用户 ID 或 ID 列表。
        :param reason: 封禁原因（可选）。
        """
        await PlatformAPI.ban_member.submit(self.session_info, user_id, reason)

    async def unban_member(self: MessageSession, user_id: str | list[str]):
        """解除场景成员的封禁状态，可能需要该场景的管理员权限。

        :param user_id: 用户 ID 或 ID 列表。
        """
        await PlatformAPI.unban_member.submit(self.session_info, user_id)

    async def grant_permission_group(
        self: MessageSession,
        user_id: str | list[str],
        permission_group_id: str | list[str],
        reason: str | None = None,
        wait: bool = False,
    ):
        """为场景成员授予平台原生权限组或角色。"""
        operation = PlatformAPI.grant_permission_group if wait else PlatformAPI.grant_permission_group.submit
        return await operation(
            self.session_info,
            user_id,
            permission_group_id,
            reason,
        )

    async def revoke_permission_group(
        self: MessageSession,
        user_id: str | list[str],
        permission_group_id: str | list[str],
        reason: str | None = None,
        wait: bool = False,
    ):
        """移除场景成员的平台原生权限组或角色。"""
        operation = PlatformAPI.revoke_permission_group if wait else PlatformAPI.revoke_permission_group.submit
        return await operation(
            self.session_info,
            user_id,
            permission_group_id,
            reason,
        )

    async def add_reaction(self: MessageSession, emoji: str) -> Any:
        """为当前消息添加反应。

        :param emoji: 反应内容（如表情符号、Unicode 字符等）。
        :return: 平台返回的反应结果。
        """
        return await PlatformAPI.add_reaction(self.session_info, cast(str, self.session_info.message_id), emoji)

    async def remove_reaction(self: MessageSession, emoji: str) -> Any:
        """删除当前消息上的指定反应。

        :param emoji: 反应内容（如表情符号、Unicode 字符等）。
        :return: 平台返回的删除结果。
        """
        return await PlatformAPI.remove_reaction(self.session_info, cast(str, self.session_info.message_id), emoji)

    async def check_native_permission(self: MessageSession, user_id: str | None = None) -> bool:
        """检查消息用户在聊天平台中是否具有管理员权限。

        :param user_id: 指定成员的平台 ID，未传入时检查消息发送者本人。
        :return: 具有平台管理员权限时返回 True，否则返回 False。
        """
        return await PlatformAPI.check_native_permission(self.session_info, user_id=user_id)

    async def check_bot_state(self: MessageSession) -> BotState:
        """返回机器人在当前场景中的成员状态与平台原生权限状态。"""
        state = await PlatformAPI.check_bot_state(self.session_info)
        self.session_info.bot_state = state
        return state

    async def call_onebot_api(self: MessageSession, api_name: str, **kwargs) -> Any:
        """调用 OneBot API。

        :param api_name: API 名称。
        :param kwargs: API 参数。
        :return: API 返回结果。
        """
        return await PlatformAPI.call_onebot_api(self.session_info, api_name=api_name, **kwargs)

    @deprecated(reason="Use `call_onebot_api` instead.")
    async def call_api(self: MessageSession, api_name: str, **kwargs):
        """调用平台 API。"""
        return await self.call_onebot_api(api_name, **kwargs)
