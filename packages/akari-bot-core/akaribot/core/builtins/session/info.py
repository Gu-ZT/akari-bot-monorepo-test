"""会话信息模块，定义和管理消息会话的信息与上下文。"""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Self

from attrs import define, field

from akaribot.core.alive import Alive
from akaribot.core.builtins.message.chain import MessageChain
from akaribot.core.builtins.session.bot_state import BotState
from akaribot.core.builtins.session.event_types import EventName
from akaribot.core.builtins.session.features import Features
from akaribot.core.builtins.session.terms import build_term_candidates
from akaribot.core.builtins.utils import command_prefix
from akaribot.core.config.base import BaseConfig, CoreConfig
from akaribot.core.database.models import TargetUnionInfo, SenderUnionInfo
from akaribot.core.i18n import Locale
from akaribot.core.logger import Logger
from akaribot.core.utils.platform_scope import resolve_platform_identity
from akaribot.core.utils.session import inject_features
from akaribot.core.utils.timezone import core_offset, format_offset, parse_offset

default_locale = BaseConfig.default_locale


async def _none():
    # 并发解析时用于占位的空协程，使 gather 的 2 路返回值位置保持固定。
    return None


def _current_client_peer_id() -> str | None:
    from akaribot.core.constants import Info

    return (Info.peer_id or None) if Info.peer_role == "client" else None


def _resolve_offset_text(value, fallback: str | None, source: str) -> str | None:
    if value is None or value == "":
        return fallback
    offset = parse_offset(value)
    if offset is None:
        Logger.warning(f"Invalid {source} timezone offset {value!r}, falling back to {fallback!r}.")
        return fallback
    return format_offset(offset)


def _resolve_offsets(
    target_union_info: TargetUnionInfo, sender_union_info: SenderUnionInfo | None
) -> tuple[str, timedelta, str | None, timedelta | None]:
    core_label = format_offset(core_offset())
    target_label = _resolve_offset_text(target_union_info.target_data.get("timezone_offset"), core_label, "scene")
    target_label = target_label or core_label
    target_offset = parse_offset(target_label)
    if target_offset is None:
        target_offset = core_offset()
        target_label = format_offset(target_offset)
    user_value = sender_union_info.sender_data.get("timezone_offset") if sender_union_info else None
    user_label = _resolve_offset_text(user_value, None, "user")
    user_offset = parse_offset(user_label) if user_label else None
    return target_label, target_offset, user_label, user_offset


@define
class EventInfo:
    """可跨进程序列化的平台事件上下文。"""

    event_name: EventName
    data: dict = field(factory=dict)
    target_id: str | None = None
    target_from: str | None = None
    client_name: str | None = None
    # 多实例的平台标识字段，语义与 SessionInfo 相同。默认实例下分别等于 client_name 与 target_from。
    platform_name: str = ""
    platform_from: str = ""
    owner_peer_id: str | None = None
    sender_id: str | None = None
    sender_from: str | None = None
    target_union_info: TargetUnionInfo | None = None
    sender_union_info: SenderUnionInfo | None = None
    target_union_id: str | None = None
    sender_union_id: str | None = None
    prefixes: list[str] = field(factory=list)

    @classmethod
    async def assign(
        cls,
        event_name: EventName,
        data: dict | None = None,
        target_id: str | None = None,
        target_from: str | None = None,
        client_name: str | None = None,
        owner_peer_id: str | None = None,
        sender_id: str | None = None,
        sender_from: str | None = None,
        create: bool = True,
    ) -> Self:
        """构建并初始化 EventInfo 对象。"""
        if target_id and target_from is None:
            target_from = Alive.determine_target_from(target_id)
        if target_from and not client_name:
            client_name = Alive.determine_client(target_from)
        if sender_id and sender_from is None:
            sender_from = Alive.determine_sender_from(sender_id)
        platform_name, platform_from = resolve_platform_identity(target_from, client_name)

        target_union_info, sender_union_info = await asyncio.gather(
            TargetUnionInfo.get_by_target_id(target_id, create) if target_id else _none(),
            SenderUnionInfo.get_by_sender_id(sender_id, create) if sender_id else _none(),
        )
        if target_id and target_union_info is None:
            raise ValueError(f"TargetUnionInfo not found for target_id: {target_id}")

        prefixes = cls._resolve_prefixes(target_union_info)
        return cls(
            event_name=event_name,
            data=data or {},
            target_id=target_id,
            target_from=target_from,
            client_name=client_name,
            platform_name=platform_name,
            platform_from=platform_from,
            owner_peer_id=owner_peer_id or _current_client_peer_id(),
            sender_id=sender_id,
            sender_from=sender_from,
            target_union_info=target_union_info,
            sender_union_info=sender_union_info,
            target_union_id=target_union_info.union_id if target_union_info else None,
            sender_union_id=sender_union_info.union_id if sender_union_info else None,
            prefixes=prefixes,
        )

    @staticmethod
    def _resolve_prefixes(target_union_info: TargetUnionInfo | None) -> list[str]:
        custom_prefixes = target_union_info.target_data.get("command_prefix", []) if target_union_info else []
        if isinstance(custom_prefixes, str):
            custom_prefixes = [custom_prefixes]
        return list(dict.fromkeys([*custom_prefixes, *command_prefix]))

    async def refresh_info(self) -> Self:
        """反序列化后从数据库恢复 Union 对象及场景前缀。"""
        target_union_info, sender_union_info = await asyncio.gather(
            TargetUnionInfo.get_by_target_id(self.target_id, create=False) if self.target_id else _none(),
            SenderUnionInfo.get_by_sender_id(self.sender_id, create=False) if self.sender_id else _none(),
        )
        if self.target_id and target_union_info is None:
            raise ValueError(f"TargetUnionInfo not found for target_id: {self.target_id}")
        self.target_union_info = target_union_info
        self.sender_union_info = sender_union_info
        self.target_union_id = target_union_info.union_id if target_union_info else None
        self.sender_union_id = sender_union_info.union_id if sender_union_info else None
        self.prefixes = self._resolve_prefixes(target_union_info)
        return self


@define
class SessionInfo:
    """可跨进程序列化的会话快照，包含平台身份、消息元数据、能力、权限及 Union 状态。"""

    target_id: str
    target_from: str
    client_name: str
    # 多实例的平台 2 段（纯字符串以便跨进程序列化），默认实例下分别等于 client_name 与
    # target_from，四元组条件回退为 2 段。缺失时按同一规则补齐。
    platform_name: str = ""
    platform_from: str = ""
    # 与平台 SDK 上下文绑定的入站会话必须路由回原始 Client 实例。
    # 主动会话保持为空，以使用服务组 anycast 路由。
    owner_peer_id: str | None = None
    sender_id: str | None = None
    sender_from: str | None = None
    sender_name: str | None = None
    message_id: str | None = None
    reply_id: str | None = None
    messages: MessageChain | None = None
    superuser: bool = False
    support_image: bool = False
    support_audio: bool = False
    support_video: bool = False
    support_mention: bool = False
    support_embed: bool = False
    support_card: bool = False
    support_delete: bool = False
    support_manage: bool = False
    support_permission_group: bool = False
    support_markdown: bool = False
    support_markdown_extension: bool = False
    support_reaction: bool = False
    support_quote: bool = False
    support_rss: bool = False
    support_typing: bool = False
    support_wait: bool = False
    support_handle_message_nodes: bool = False
    support_private_msg: bool = False
    support_action_text: bool = False
    support_button: bool = False
    support_markdown_toggle: bool = False
    timestamp: float | None = None
    session_id: str | None = None
    # 场景 Union 由 assign() 解析，无法解析时即抛出异常，因此此后必定有值。
    # 用户 Union 则不同，缺少 sender_id 的会话（如主动推送场景）不存在该对象。
    target_union_info: TargetUnionInfo = field(default=None)
    sender_union_info: SenderUnionInfo | None = None
    target_union_id: str = ""
    sender_union_id: str | None = None
    # 当前场景在其场景组内的消息通道编号，同组同号即现实中的同一场景，参见 channel_key。
    target_channel_id: int = 1
    banned_users: list | None = None
    custom_admins: list | None = None
    # 会话均通过 assign() 创建并按场景语言赋值。此处的默认值仅用于反序列化等未赋值情形，
    # 声明为非可选以避免各调用点执行无谓的空值检查。
    locale: Locale = field(factory=lambda: Locale(default_locale))
    _tz_offset: str | None = None
    timezone_offset: timedelta | None = None
    _display_tz_offset: str | None = None
    display_timezone_offset: timedelta | None = None
    bot_name: str | None = None
    bot_id: str | None = None
    # 平台按当前场景返回的权限快照。由 MessageSession.check_bot_state() 写入。
    bot_state: BotState | None = None
    muted: bool | None = None
    enabled_modules: list | None = None
    petal: int | None = None
    prefixes: list[str] = field(factory=list)
    # 平台消息入口额外声明的前缀（如 Discord Slash、QQ 官方的 `/`）。
    # refresh_info() 会刷新数据库中的自定义前缀，但必须保留这一组入口能力。
    platform_prefixes: list[str] = field(factory=list)
    # 主动推送的备用场景 ID 列表。本次发送失败时由客户端回调服务端，改用列表中的下一场景重新发送。
    next_hops: list[str] = field(factory=list)
    ctx_slot: int | None = 0
    fetch: bool = False
    # 是否为私聊场景，由平台适配器在构造会话时判定。
    # 各平台对私聊的表达不同（如 QQ 的 Private、Discord 的 DM 频道、QQ 官方的 C2C 与频道私聊），核心不作推断。
    is_private: bool = False
    require_enable_modules: bool = True
    read_all_messages: bool = True
    require_check_dirty_words: bool = False
    use_url_manager: bool = False
    use_url_md_format: bool = False
    use_running_mention: bool = True
    # 单次处理流程内的临时数据，assign() 必定赋值且会被就地修改，因此必须为每个实例独立创建。
    tmp: dict[str, str] = field(factory=dict)

    @classmethod
    async def assign(
        cls,
        target_id: str,
        client_name: str | None = None,
        owner_peer_id: str | None = None,
        target_from: str | None = None,
        sender_id: str | None = None,
        bot_id: str | None = None,
        sender_from: str | None = None,
        sender_name: str | None = None,
        message_id: str | None = None,
        reply_id: str | None = None,
        messages: MessageChain | None = None,
        prefixes: list[str] | None = [],  # skipcq
        ctx_slot: int = 0,
        fetch: bool = False,
        is_private: bool = False,
        create: bool = True,
        features: Features | None = None,
        tmp: dict[str, str] | None = None,
        platform_name: str | None = None,
        platform_from: str | None = None,
    ) -> Self:
        """构建并初始化 SessionInfo 对象。

        :param platform_name: 平台展示名称，未提供时使用当前进程的 Info.platform_name（平台进程内可用）。
        :param platform_from: 平台场景前缀，未提供时由 target_from 的客户端段替换生成。
        :return: SessionInfo 对象。
        """
        if target_from is None:
            target_from = Alive.determine_target_from(target_id)
        # 场景与用户的 Union 解析互不依赖，并发执行可节省往返等待时间。
        # 主数据库位于远端时，该项延迟按单次往返的网络延迟计算。
        target_union_info, sender_union_info = await asyncio.gather(
            TargetUnionInfo.get_by_target_id(target_id, create),
            SenderUnionInfo.get_by_sender_id(sender_id, create) if sender_id else _none(),
        )
        if target_union_info is None:
            raise ValueError(f"TargetUnionInfo not found for target_id: {target_id}")
        if sender_from is None and sender_id:
            sender_from = Alive.determine_sender_from(sender_id)
        if not client_name:
            client_name = Alive.determine_client(target_from)
        platform_name, platform_from = resolve_platform_identity(target_from, client_name, platform_name, platform_from)
        timestamp = datetime.now().timestamp()
        timestamp = time.time()
        session_id = str(uuid.uuid4())
        locale = Locale(target_union_info.locale, term_candidates=build_term_candidates(target_from, is_private))
        bot_name = locale.t("bot_name")
        target_label, target_offset, user_label, user_offset = _resolve_offsets(target_union_info, sender_union_info)
        platform_prefixes = list(prefixes) if prefixes is not None else []
        custom_prefixes = target_union_info.target_data.get("command_prefix", [])
        if isinstance(custom_prefixes, str):
            custom_prefixes = [custom_prefixes]
        prefixes = (
            list(dict.fromkeys([*platform_prefixes, *custom_prefixes, *command_prefix])) if prefixes is not None else []
        )

        tmp = tmp or {}

        _c = cls(
            target_id=target_id,
            target_from=target_from,
            client_name=client_name,
            platform_name=platform_name,
            platform_from=platform_from,
            owner_peer_id=owner_peer_id or (None if fetch else _current_client_peer_id()),
            sender_id=sender_id,
            sender_from=sender_from,
            sender_name=sender_name,
            message_id=message_id,
            reply_id=reply_id,
            bot_id=bot_id,
            messages=messages,
            superuser=sender_union_info.superuser if sender_union_info else False,
            banned_users=target_union_info.banned_users,
            custom_admins=target_union_info.custom_admins,
            timestamp=timestamp,
            session_id=session_id,
            target_union_info=target_union_info,
            sender_union_info=sender_union_info,
            target_union_id=target_union_info.union_id,
            sender_union_id=sender_union_info.union_id if sender_union_info else None,
            target_channel_id=target_union_info.bind.channel_id if target_union_info.bind else 1,
            locale=locale,
            muted=target_union_info.muted,
            bot_name=bot_name,
            tz_offset=target_label,
            enabled_modules=target_union_info.modules,
            timezone_offset=target_offset,
            display_tz_offset=user_label,
            display_timezone_offset=user_offset,
            petal=sender_union_info.petal if sender_union_info else None,
            prefixes=prefixes,
            platform_prefixes=platform_prefixes,
            ctx_slot=ctx_slot,
            fetch=fetch,
            is_private=is_private,
            tmp=tmp,
        )

        if features:
            _c = inject_features(session=_c, features=features)

        if fetch:
            get_params = {}
            if client_name:
                from akaribot.core.queue.peer import ServiceRoute
                from akaribot.core.queue.rpc import get_default_peer

                routed_peer = await get_default_peer().registry.select_route(
                    ServiceRoute(service=client_name, routing_key=target_id, role="client")
                )
                if routed_peer is not None:
                    Alive.refresh_peer(
                        routed_peer.peer_id,
                        routed_peer.service,
                        role=routed_peer.role,
                        state=routed_peer.state,
                        capabilities=list(routed_peer.capabilities),
                        metadata=routed_peer.metadata,
                        lease_until=routed_peer.lease_until,
                    )
                    get_params = routed_peer.metadata
            if get_params:
                _c.ctx_slot = get_params.get("ctx_slot_index", 999)
                routed_platform_name = get_params.get("platform_name")
                if routed_platform_name:
                    # 主动会话在 Server 进程构造，当前进程的 Info.platform_name 为 "Server"。
                    # 平台名称仅能从被路由到的客户端元数据中获取，否则平台级声明无法作用于该会话。
                    _c.platform_name, _c.platform_from = resolve_platform_identity(
                        _c.target_from, _c.client_name, str(routed_platform_name)
                    )
                features = get_params.get("features", None)
                if isinstance(features, dict):
                    from akaribot.core.builtins.converter import converter

                    features = converter.structure(features, Features)
                if features:
                    _c = inject_features(session=_c, features=features)

        return _c

    async def refresh_info(self):
        """从数据库同步会影响当前消息解析的 Union 状态。"""
        # 跨进程反序列化的会话（包含升级前入队的旧消息）可能缺少平台 2 段。此处按当前已知的
        # client_name / target_from 补齐，缺少字段时回退为 2 段判定条件，避免误判定为其他实例。
        self.platform_name, self.platform_from = resolve_platform_identity(
            self.target_from, self.client_name, self.platform_name, self.platform_from
        )
        # SessionInfo 是入队时快照，其间权限、禁止发言、语言与前缀可能已被改动。
        # 若仅替换 ORM 对象而保留生成字段，会导致 parser 按入队时的旧状态执行。
        sender_union_info, target_union_info = await asyncio.gather(
            SenderUnionInfo.get_by_sender_id(self.sender_id, create=False) if self.sender_id else _none(),
            TargetUnionInfo.get_by_target_id(self.target_id, create=False) if self.target_id else _none(),
        )
        # assign() 已在平台进程为入站消息创建双方映射。消息排队期间若管理员删除了
        # 对应 Union，刷新时不得重新创建默认状态继续执行。否则会恢复已删除的身份，
        # 并可能绕过原 Union 上的封禁、禁止发言或模块配置。
        if self.sender_id and sender_union_info is None:
            raise ValueError(f"SenderUnionInfo not found for sender_id: {self.sender_id}")
        if self.target_id and target_union_info is None:
            raise ValueError(f"TargetUnionInfo not found for target_id: {self.target_id}")
        self.sender_union_info = sender_union_info
        self.sender_union_id = sender_union_info.union_id if sender_union_info else None
        self.superuser = sender_union_info.superuser if sender_union_info else False
        self.petal = sender_union_info.petal if sender_union_info else None
        self.target_union_info = target_union_info
        self.target_union_id = target_union_info.union_id
        self.banned_users = target_union_info.banned_users
        self.custom_admins = target_union_info.custom_admins
        self.muted = target_union_info.muted
        self.locale = Locale(
            target_union_info.locale, term_candidates=build_term_candidates(self.target_from, self.is_private)
        )
        self.bot_name = self.locale.t("bot_name")
        (
            self._tz_offset,
            self.timezone_offset,
            self._display_tz_offset,
            self.display_timezone_offset,
        ) = _resolve_offsets(target_union_info, sender_union_info)
        custom_prefixes = target_union_info.target_data.get("command_prefix", [])
        if isinstance(custom_prefixes, str):
            custom_prefixes = [custom_prefixes]
        self.prefixes = list(dict.fromkeys([*self.platform_prefixes, *custom_prefixes, *command_prefix]))
        from akaribot.core.loader import ModulesManager

        enabled_modules = []
        for module_name in target_union_info.modules or []:
            related_names = ModulesManager.get_module_and_alias_first_words(module_name) or [module_name]
            enabled_modules.extend(name for name in related_names if name not in enabled_modules)
        self.enabled_modules = enabled_modules
        bind = self.target_union_info.bind if self.target_union_info else None
        self.target_channel_id = bind.channel_id if bind else 1

    def get_common_target_id(self) -> str:
        """获取场景的常用 ID。"""
        return self.target_id.split("|")[-1]

    def get_common_sender_id(self) -> str:
        """获取用户的常用 ID。"""
        if self.sender_id:
            return self.sender_id.split("|")[-1]
        return ""

    @property
    def channel_key(self) -> str:
        """现实场景的标识，形如 ``UTID|8B1F...|1``。

        :return: Union ID 与消息通道编号拼接生成的键。
        """
        return f"{self.target_union_id}|{self.target_channel_id}"

    @property
    def typing_prompt_enabled(self) -> bool:
        """当前会话是否应显示“正在输入……”提示。

        :return: 是否显示输入提示，无法获取用户偏好时不显示。
        """
        if not self.sender_union_info:
            return False
        return self.sender_union_info.sender_data.get("typing_prompt", True)

    @property
    def invalid_module_prompt_enabled(self) -> bool:
        """当前会话是否应提示所输入的模块不存在。

        :return: 是否发出提示，场景未设置时默认发出。
        """
        return self.target_union_info.target_data.get("invalid_module_prompt", True)

    @property
    def emote_enabled(self) -> bool:
        """当前会话是否使用表情资源。"""
        target_data = (self.target_union_info.target_data or {}) if self.target_union_info else {}
        return CoreConfig.use_emote and target_data.get("use_emote", True)

    @property
    def dark_mode(self) -> bool:
        """当前会话是否使用深色模式渲染图片。

        :return: 是否使用深色模式，未设置或会话缺少用户信息时返回 False。
        """
        if not self.sender_union_info:
            return False
        return self.sender_union_info.sender_data.get("dark_mode", False)

    @property
    def target_offset(self) -> timedelta:
        """模块业务使用的场景偏移量。"""
        if self.timezone_offset is not None:
            return self.timezone_offset
        if self._tz_offset:
            offset = parse_offset(self._tz_offset)
            if offset is not None:
                return offset
        return core_offset()

    @property
    def display_offset(self) -> timedelta:
        """向用户展示时间使用的偏移量。"""
        if self.display_timezone_offset is not None:
            return self.display_timezone_offset
        if self._display_tz_offset:
            offset = parse_offset(self._display_tz_offset)
            if offset is not None:
                return offset
        return self.target_offset

    @property
    def tz(self) -> tzinfo:
        """模块业务使用的时区。"""
        return timezone(self.target_offset)

    @property
    def display_tz(self) -> tzinfo:
        """向用户展示时间使用的时区。"""
        return timezone(self.display_offset)

    @property
    def tz_label(self) -> str:
        """场景偏移量的规范字符串。"""
        return format_offset(self.target_offset)

    @property
    def display_tz_label(self) -> str:
        """展示偏移量的规范字符串。"""
        return format_offset(self.display_offset)

    def now(self) -> datetime:
        """获取场景时区的当前时间。"""
        return datetime.now(self.tz)

    def today(self) -> date:
        """获取场景时区的当前日期。"""
        return self.now().date()


@define
class FetchedSessionInfo(SessionInfo):
    """主动获取的消息会话信息。"""


@define
class ModuleHookContext:
    """模块任务上下文，主要用于传递模块任务的参数。"""

    args: dict
    session_info: SessionInfo | None = None


__all__ = ["EventInfo", "SessionInfo", "FetchedSessionInfo", "ModuleHookContext"]
