"""消息会话内部模块，组合各能力 Mixin 并提供核心消息会话类型。"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any, Match

from akari_bot_i18n.i18n import Locale
from attrs import define, field
from deprecated import deprecated

from akaribot.core.builtins.filter import filter_badwords
from akaribot.core.builtins.message.chain import MessageChain
from akaribot.core.builtins.message.internal import I18NContext
from akaribot.core.builtins.session.formatting import SessionFormattingMixin
from akaribot.core.builtins.session.info import FetchedSessionInfo, SessionInfo
from akaribot.core.builtins.session.lock import ExecutionLockList, ExecutionState
from akaribot.core.builtins.session.messaging import (
    FinishedSession,
    SessionMessagingMixin,
    _filter_message_chain_badwords,
    _is_remote_context_unavailable,
    _outgoing_chain_fingerprint,
    _snapshot_chain_value,
    normalize_outgoing_chain,
)
from akaribot.core.builtins.session.moderation import SessionModerationMixin
from akaribot.core.builtins.session.waiting import (
    SessionWaitingMixin,
    _is_confirm_token,
    _is_confirmation_message,
    _quick_confirm,
    confirm_prompt_key,
    normalize_confirm_token,
)
from akaribot.core.config.base import BaseConfig, CoreConfig
from akaribot.core.logger import Logger
from akaribot.core.services.media import compress_media_chain

if TYPE_CHECKING:
    default_locale: str
    quick_confirm: bool


def _default_locale() -> str:
    if "default_locale" in globals():
        return str(globals()["default_locale"])
    return BaseConfig.default_locale


@define
class MessageSession(
    SessionMessagingMixin,
    SessionModerationMixin,
    SessionWaitingMixin,
    SessionFormattingMixin,
):
    """消息会话类，提供发送消息、接收回复与等待输入等交互接口。

    每个消息会话对应某个平台中的一条消息。

    属性说明：
        - `session_info`：包含会话基本信息的会话信息对象。
        - `sent`：已发送消息链列表，用于记录消息历史。
        - `trigger_msg`：触发当前会话的原始消息文本。
        - `matched_msg`：正则表达式或其他匹配的结果。
        - `parsed_msg`：已解析的消息内容（例如命令参数）。
    """

    session_info: SessionInfo

    sent: list[MessageChain] = field(factory=list)

    trigger_msg: str = ""

    matched_msg: Match[str] | tuple[Any, ...] | None = None

    parsed_msg: dict = field(factory=dict)

    # 本次解析命中的选项组字面量，按模板出现顺序排列，供参数注入使用。
    parsed_choices: list[str] = field(factory=list, repr=False, eq=False)

    # 别名改写前实际输入的命令首词。模块别名可能将白名单命令并入其他模块（例如 merge 指向 bind），
    # 退役策略解析后仍需要据此判断是否放行。
    command_original_word: str = field(default="", repr=False, eq=False)

    # 仅存在于 Server 进程中的命令执行状态。wait_* 获取的回复会话共享同一对象，
    # 嵌套等待据此释放或重新获取同一租约，并由原始解析器统一释放平台上下文。
    _execution_state: ExecutionState = field(factory=ExecutionState, repr=False, eq=False)
    _execution_state_owner: bool = field(default=True, repr=False, eq=False)
    # 当前会话在本次解析执行中获取的租约令牌。等待结果会话与外层命令共享 ExecutionState，
    # 必须通过该令牌区分当前会话获取的租约与共享状态中其他会话的租约，避免误释放其他会话的执行锁。
    _execution_lock_token: str | None = field(default=None, repr=False, eq=False)

    def _share_execution_state(self, result: MessageSession) -> None:
        result._execution_state = ExecutionLockList.state(self)
        result._execution_state_owner = False

    def _adopt_wait_result(self, result: MessageSession) -> None:
        self._share_execution_state(result)
        ExecutionLockList.state(self).held_contexts.append(result)

    async def release_execution_resources(self) -> None:
        """由原始解析器在命令结束时释放全部等待结果上下文。"""
        if not getattr(self, "_execution_state_owner", True):
            return
        state = ExecutionLockList.state(self)
        held_contexts = list(state.held_contexts)
        state.held_contexts.clear()
        if not held_contexts:
            return
        pending = held_contexts
        failures: list[tuple[MessageSession, BaseException]] = []
        # release_context 属于跨进程操作，遇到瞬时队列或平台异常时重试 1 次，防止已持有的上下文永久残留。
        # 成功项仅释放 1 次，仅对失败项重试。
        for attempt in range(2):
            results = await asyncio.gather(*(result.release() for result in pending), return_exceptions=True)
            failures = [
                (result, error)
                for result, error in zip(pending, results, strict=True)
                if isinstance(error, BaseException)
            ]
            if not failures:
                return
            pending = [result for result, _error in failures]
            if attempt == 0:
                await asyncio.sleep(0)
        for _result, error in failures:
            Logger.error(f"Failed to release a wait-result context after retry: {error!r}")

    @property
    @deprecated(reason="Use `session_info` instead.")
    def target(self) -> SessionInfo:
        """（已弃用）获取会话信息。

        :return: 会话信息对象。
        """
        return self.session_info

    @classmethod
    async def from_session_info(cls, session: SessionInfo):
        """从会话信息创建消息会话实例。

        :param session: 会话信息对象。
        :return: 消息会话实例。
        """
        return cls(session_info=session)

    @property
    def t(self):
        """返回当前会话的翻译函数。"""
        if self.session_info:
            return self.session_info.locale.t
        Logger.warning("SessionInfo is not available, returning default language for translation function.")
        default_locale = _default_locale()
        return Locale(default_locale).t

    @property
    def t_str(self):
        """返回当前会话的字符串翻译函数。"""
        if self.session_info:
            return self.session_info.locale.t_str
        Logger.warning("SessionInfo is not available, returning default language for translation function.")
        default_locale = _default_locale()
        return Locale(default_locale).t_str

    waitConfirm = SessionWaitingMixin.wait_confirm
    waitNextMessage = SessionWaitingMixin.wait_next_message
    waitReply = SessionWaitingMixin.wait_reply
    waitAnyone = SessionWaitingMixin.wait_anyone
    checkPermission = SessionFormattingMixin.check_permission
    checkSuperUser = SessionFormattingMixin.check_super_user
    sendMessage = SessionMessagingMixin.send_message
    sendDirectMessage = SessionMessagingMixin.send_direct_message
    asDisplay = SessionMessagingMixin.as_display
    checkNativePermission = SessionModerationMixin.check_native_permission
    checkBotState = SessionModerationMixin.check_bot_state
    callOneBotAPI = SessionModerationMixin.call_onebot_api

    def __hash__(self):
        return hash(self.session_info.session_id)

    def __eq__(self, other):
        """比较 2 个消息会话对象，仅当会话 ID 相同时判定为相等。

        :param other: 另一个对象。
        :return: 相等时返回 True，否则返回 False。
        """
        if isinstance(other, MessageSession):
            return self.session_info.session_id == other.session_info.session_id
        return False


@define
class FetchedMessageSession(MessageSession):
    """主动获取的消息会话。"""

    @classmethod
    async def from_session_info(cls, session: FetchedSessionInfo | SessionInfo):
        """从会话信息创建主动获取的消息会话实例。

        :param session: 常规 SessionInfo 或 FetchedSessionInfo 对象。
        :return: FetchedMessageSession 实例。
        """
        return cls(session_info=session)


def __getattr__(name: str):
    if name == "default_locale":
        return BaseConfig.default_locale
    if name == "quick_confirm":
        return bool(CoreConfig.quick_confirm)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "FetchedMessageSession",
    "FinishedSession",
    "I18NContext",
    "MessageSession",
    "SessionInfo",
    "_default_locale",
    "_filter_message_chain_badwords",
    "_is_confirm_token",
    "_is_confirmation_message",
    "_is_remote_context_unavailable",
    "_outgoing_chain_fingerprint",
    "_quick_confirm",
    "_snapshot_chain_value",
    "compress_media_chain",
    "confirm_prompt_key",
    "filter_badwords",
    "normalize_confirm_token",
    "normalize_outgoing_chain",
]
