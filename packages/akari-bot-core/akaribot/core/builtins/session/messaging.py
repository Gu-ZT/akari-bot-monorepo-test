"""消息会话的消息发送、出站规范化、上下文托管与输入状态 Mixin。"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
import sys
from typing import TYPE_CHECKING, Any, Coroutine, NoReturn, cast

from attrs import define, fields as attrs_fields, has as attrs_has

from akaribot.core.builtins.filter import filter_badwords
from akaribot.core.builtins.message.chain import Chainable, MessageChain, MessageNodes, get_message_chain
from akaribot.core.builtins.message.internal import CardElement, I18NContext, PlainElement
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.core.builtins.session.lock import ExecutionLockList
from akaribot.core.builtins.session.tasks import SessionTaskManager
from akaribot.core.builtins.types import MessageElement
from akaribot.core.constants import SessionContextUnavailable, SessionFinished
from akaribot.core.logger import Logger
from akaribot.core.queue.contracts import PlatformAPI
from akaribot.core.queue.errors import RpcRemoteError
from akaribot.core.services.media import compress_media_chain
from akaribot.core.utils.button import bind_callback_reply_ids, public_button_reply_ids

if TYPE_CHECKING:
    from .internal import MessageSession


def _internal_attr(name: str, fallback: Any) -> Any:
    internal_mod = sys.modules.get("akaribot.core.builtins.session.internal")
    if internal_mod is not None and name in internal_mod.__dict__:
        return internal_mod.__dict__[name]
    return fallback


def _msgnode2image():
    from akaribot.core.services.image import msgnode2image

    return msgnode2image


def _parser_hooks():
    from akaribot.core.builtins.parser import hooks

    return hooks


def _is_remote_context_unavailable(exc: RpcRemoteError) -> bool:
    # 平台进程可能仅返回 ValueError 文本，此时按消息内容回退。
    if exc.remote_type == SessionContextUnavailable.__name__:
        return True
    return exc.remote_type == ValueError.__name__ and str(exc) == "Session not found in context"


def _filter_message_chain_badwords(
    chain: MessageChain | MessageNodes, session_info: SessionInfo
) -> MessageChain | MessageNodes:
    if isinstance(chain, MessageNodes):
        chain.values = [cast(MessageChain, _filter_message_chain_badwords(node, session_info)) for node in chain.values]
        return chain

    filter_fn = _internal_attr("filter_badwords", filter_badwords)
    for element in chain.values:
        if isinstance(element, PlainElement):
            element.text = session_info.locale.t_str(filter_fn(element.text))
        elif isinstance(element, CardElement):
            for attribute in ("title", "description"):
                if text := getattr(element, attribute):
                    setattr(element, attribute, session_info.locale.t_str(filter_fn(text)))
    return chain


def _snapshot_chain_value(value: Any, seen: set[int]) -> Any:
    if value is None or isinstance(value, (str, bytes, int, float, bool)):
        return (type(value), value)
    obj_id = id(value)
    if obj_id in seen:
        return object()
    seen.add(obj_id)
    try:
        if isinstance(value, MessageChain):
            return ("MessageChain", tuple(_snapshot_chain_value(item, seen) for item in value.values))
        if isinstance(value, MessageNodes):
            return ("MessageNodes", value.name, tuple(_snapshot_chain_value(node, seen) for node in value.values))
        if isinstance(value, (list, tuple)):
            return (type(value), tuple(_snapshot_chain_value(item, seen) for item in value))
        if isinstance(value, dict):
            return ("dict", tuple((k, _snapshot_chain_value(v, seen)) for k, v in value.items()))
        if attrs_has(type(value)):
            return (
                type(value),
                tuple((f.name, _snapshot_chain_value(getattr(value, f.name), seen)) for f in attrs_fields(type(value))),
            )
        return object()
    finally:
        seen.discard(obj_id)


def _outgoing_chain_fingerprint(chain: Any) -> Any:
    return _snapshot_chain_value(chain, set())


async def normalize_outgoing_chain(session_info: SessionInfo, chain: Any, disable_secret_check: bool):
    """规范化 Hook 改写后的最终出站消息链。"""
    if not isinstance(chain, (MessageChain, MessageNodes)):
        chain = get_message_chain(session_info, chain=chain)
    chain = _filter_message_chain_badwords(chain, session_info)
    if isinstance(chain, MessageNodes) and not session_info.support_handle_message_nodes:
        chain = MessageChain.assign(await _msgnode2image()(chain, session=session_info))
    if isinstance(chain, MessageChain):
        compress_fn = _internal_attr("compress_media_chain", compress_media_chain)
        chain = await compress_fn(chain)
        if chain is None:
            return None
    if not chain.is_safe and not disable_secret_check:
        chain = MessageChain.assign(I18NContext("error.message.chain.unsafe"))
    return chain


@define
class FinishedSession:
    """已结束会话类，表示已完成的消息发送会话。"""

    session: SessionInfo
    message_id: list[int] | list[str] | int | str | None = None

    @classmethod
    def assign(cls, session: SessionInfo, message_id: list[int] | list[str] | int | str):
        """创建 FinishedSession 实例。

        :param session: 消息会话信息。
        :param message_id: 消息 ID，传入单个值时转换为列表。
        :return: FinishedSession 实例。
        """
        if isinstance(message_id, int):
            message_id = [message_id]
        elif isinstance(message_id, str):
            message_id = [message_id]
        return cls(session, message_id)

    async def delete(self):
        """删除该消息。"""
        await PlatformAPI.delete_message.submit(self.session, cast(str | list[str], self.message_id))

    def __str__(self):
        """返回字符串表示。"""
        return f"FinishedSession(message_id={self.message_id})"


class SessionMessagingMixin:
    """消息发送、私聊投递、消息展示与输入提示控制 Mixin。"""

    __slots__ = ()

    if TYPE_CHECKING:
        session_info: SessionInfo

    async def send_message(
        self: MessageSession,
        message_chain: Chainable,
        quote: bool = True,
        disable_secret_check: bool = False,
        callback: Any | None = None,
        callback_id: str | None = None,
        callback_timeout: float | None = SessionTaskManager.CALLBACK_TTL,
        callback_once: bool = False,
    ) -> FinishedSession:
        """向会话发送消息。

        :param message_chain: 消息链，传入 str 时自动创建包含 PlainElement 的消息链。
        :param quote: 是否引用原始消息，默认为 True。
        :param disable_secret_check: 是否禁用消息安全检查，默认为 False。
        :param callback: 可选的回调函数，在收到对应回复或按钮交互时执行。
        :param callback_id: 按钮交互使用的虚拟回复 ID，通常由框架自动生成。
        :param callback_timeout: 回调有效秒数，默认为 1800 秒（30 分钟），None 表示不自动过期。
        :param callback_once: 是否在首次触发后立即失效，默认为 False。
        :return: FinishedSession 对象，包含消息 ID，可用于后续操作。
        :raises SessionContextUnavailable: 当平台会话上下文不可用时抛出。
        """
        chain = get_message_chain(self.session_info, chain=message_chain)
        chain = _filter_message_chain_badwords(chain, self.session_info)

        if isinstance(chain, MessageNodes) and not self.session_info.support_handle_message_nodes:
            chain = MessageChain.assign(await _msgnode2image()(chain, session=self.session_info))

        if isinstance(chain, MessageChain):
            compress_fn = _internal_attr("compress_media_chain", compress_media_chain)
            chain = await compress_fn(chain)
            if chain is None:
                return cast(FinishedSession, None)

        if not chain.is_safe and not disable_secret_check:
            chain = MessageChain.assign(I18NContext("error.message.chain.unsafe"))

        # 在回调注册之前执行，避免任务取消时残留待处理的注册记录。
        hooks = _parser_hooks()

        outgoing_payload = hooks.OutgoingPayload(chain=chain, quote=quote)
        before_fingerprint = _outgoing_chain_fingerprint(chain)
        stop_send = await hooks.dispatch_outgoing_before_send(self, outgoing_payload)
        if isinstance(stop_send, hooks.Stop):
            return FinishedSession(self.session_info, [])
        chain = outgoing_payload.chain
        quote = outgoing_payload.quote

        # 仅当 Hook 替换或就地修改了消息链时重新执行完整发送规范化。
        if _outgoing_chain_fingerprint(chain) != before_fingerprint:
            chain = await normalize_outgoing_chain(self.session_info, chain, disable_secret_check)
            if chain is None:
                return cast(FinishedSession, None)
            outgoing_payload.chain = chain

        callback_reply_ids = bind_callback_reply_ids(chain, callback_id) if callback else []

        # 在平台发送前为每个回调创建独立注册记录。
        callback_handle = None
        if callback:
            callback_handle = SessionTaskManager.add_callback(
                self,
                list(callback_reply_ids),
                callback,
                fallback_ids=self.session_info.bot_id,
                timeout=callback_timeout,
                once=callback_once,
                allow_all_reply_ids=public_button_reply_ids(chain),
            )

        try:
            return_val = await PlatformAPI.send_message(
                self.session_info,
                chain,
                quote=quote,
            )
        except (asyncio.CancelledError, SystemExit, KeyboardInterrupt):
            SessionTaskManager.remove_callback(callback_handle)
            raise
        except RpcRemoteError as exc:
            SessionTaskManager.remove_callback(callback_handle)
            await hooks.dispatch_outgoing_result(self, outgoing_payload, ok=False)
            if _is_remote_context_unavailable(exc):
                # 会话上下文不可用时，交由调用方按可恢复的会话失效处理，避免将
                # 跨进程错误直接抛出至模块层。
                raise SessionContextUnavailable(str(exc)) from exc
            raise
        except BaseException:
            SessionTaskManager.remove_callback(callback_handle)
            await hooks.dispatch_outgoing_result(self, outgoing_payload, ok=False)
            raise

        if return_val:
            if callback:
                message_ids = return_val
                if isinstance(message_ids, (str, int)):
                    message_ids = [message_ids]
                callback_targets = [str(message_id) for message_id in message_ids]

                if callback_targets:
                    if callback_handle is not None:
                        # 回调在发送响应前可能已撤销、过期，或因一次性回调已触发而移除。
                        # 此时 extend 返回 None，直接跳过重新注册。
                        callback_handle = SessionTaskManager.extend_callback(callback_handle, callback_targets)
                    else:
                        callback_targets.extend(
                            reply_id for reply_id in callback_reply_ids if reply_id not in callback_targets
                        )
                        callback_handle = SessionTaskManager.add_callback(
                            self,
                            callback_targets,
                            callback,
                            fallback_ids=self.session_info.bot_id,
                            timeout=callback_timeout,
                            once=callback_once,
                            allow_all_reply_ids=public_button_reply_ids(chain),
                        )
                else:
                    # 空 ID 表示平台发送失败，必须移除回调以避免为无效消息保留注册。
                    SessionTaskManager.remove_callback(callback_handle)

            # 观察快照携带真实消息 ID 与最终发送内容。耗时较长的观察者不会延长回调未绑定窗口。
            await hooks.dispatch_outgoing_result(self, outgoing_payload, ok=True, message_ids=return_val)
            return FinishedSession(self.session_info, return_val)
        SessionTaskManager.remove_callback(callback_handle)
        await hooks.dispatch_outgoing_result(self, outgoing_payload, ok=False, message_ids=[])
        return FinishedSession(self.session_info, [])

    async def finish(
        self: MessageSession,
        message_chain: Chainable | None = None,
        quote: bool = True,
        disable_secret_check: bool = False,
        callback: Coroutine | None = None,
        callback_id: str | None = None,
        callback_timeout: float | None = SessionTaskManager.CALLBACK_TTL,
        callback_once: bool = False,
    ) -> NoReturn:
        """向会话返回消息并结束当前会话，模块后续代码跳过执行。

        :param message_chain: 消息链，传入 str 时自动创建包含 PlainElement 的消息链，可不填写。
        :param quote: 是否引用原始消息，默认为 True。
        :param disable_secret_check: 是否禁用消息安全检查，默认为 False。
        :param callback: 可选的回调函数，在收到对应回复或按钮交互时执行。
        :param callback_id: 按钮交互使用的虚拟回复 ID，通常由框架自动生成。
        :param callback_timeout: 回调有效秒数，默认为 1800 秒（30 分钟），None 表示不自动过期。
        :param callback_once: 是否在首次触发后立即失效，默认为 False。
        :raises SessionFinished: 始终抛出此异常以终止会话处理。
        """
        f = None
        if message_chain:
            f = await self.send_message(
                message_chain,
                disable_secret_check=disable_secret_check,
                quote=quote,
                callback=callback,
                callback_id=callback_id,
                callback_timeout=callback_timeout,
                callback_once=callback_once,
            )
        raise SessionFinished(f)

    async def send_direct_message(
        self: MessageSession,
        message_chain: Chainable,
        disable_secret_check: bool = False,
    ):
        """直接向会话提交发送消息任务。

        :param message_chain: 消息链，传入 str 时自动创建包含 PlainElement 的消息链。
        :param disable_secret_check: 是否禁用消息安全检查，默认为 False。
        """
        chain = get_message_chain(session=self.session_info, chain=message_chain)
        chain = _filter_message_chain_badwords(chain, self.session_info)
        if isinstance(chain, MessageNodes):
            chain = MessageChain.assign(await _msgnode2image()(chain, session=self.session_info))
        if not chain.is_safe and not disable_secret_check:
            chain = MessageChain.assign(I18NContext("error.message.chain.unsafe"))
        compress_fn = _internal_attr("compress_media_chain", compress_media_chain)
        chain = await compress_fn(chain)
        if chain is None:
            return None

        hooks = _parser_hooks()

        outgoing_payload = hooks.OutgoingPayload(chain=chain)
        before_fingerprint = _outgoing_chain_fingerprint(chain)
        stop_send = await hooks.dispatch_outgoing_before_send(self, outgoing_payload)
        if isinstance(stop_send, hooks.Stop):
            return None
        chain = outgoing_payload.chain
        if _outgoing_chain_fingerprint(chain) != before_fingerprint:
            chain = await normalize_outgoing_chain(self.session_info, chain, disable_secret_check)
            if chain is None:
                return None
            outgoing_payload.chain = chain

        try:
            await PlatformAPI.send_message.submit(self.session_info, chain, quote=outgoing_payload.quote)
        except (asyncio.CancelledError, SystemExit, KeyboardInterrupt):
            raise
        except BaseException:
            await hooks.dispatch_outgoing_result(self, outgoing_payload, ok=False)
            raise
        # submit 仅代表已接受投递，实际送达后才发布 sent 事件。

    async def send_private_message(
        self: MessageSession,
        message_chain: Chainable,
        user_id: str | None = None,
        disable_secret_check: bool = False,
    ) -> list[str]:
        """向指定用户单独发送私聊消息。

        :param message_chain: 消息链，传入 str 时自动创建包含 PlainElement 的消息链。
        :param user_id: 带平台前缀的目标用户 ID，未传入时默认发送给触发当前会话的发送者。
        :param disable_secret_check: 是否禁用消息安全检查，默认为 False。
        :return: 消息 ID 列表，为空表示发送失败（例如平台不支持私聊或对方未与机器人建立私聊）。
        """
        user_id = user_id or self.session_info.sender_id
        if not user_id:
            return []

        # 平台不支持私聊时无需经过队列，直接返回失败结果。
        if not self.session_info.support_private_msg:
            return []

        chain = get_message_chain(self.session_info, chain=message_chain)
        chain = _filter_message_chain_badwords(chain, self.session_info)
        if isinstance(chain, MessageNodes):
            chain = MessageChain.assign(await _msgnode2image()(chain, session=self.session_info))
        if not chain.is_safe and not disable_secret_check:
            chain = MessageChain.assign(I18NContext("error.message.chain.unsafe"))

        compress_fn = _internal_attr("compress_media_chain", compress_media_chain)
        chain = await compress_fn(chain)
        if chain is None:
            return []

        hooks = _parser_hooks()

        outgoing_payload = hooks.OutgoingPayload(chain=chain, quote=False)
        before_fingerprint = _outgoing_chain_fingerprint(chain)
        stop_send = await hooks.dispatch_outgoing_before_send(self, outgoing_payload)
        if isinstance(stop_send, hooks.Stop):
            return []
        chain = outgoing_payload.chain
        if _outgoing_chain_fingerprint(chain) != before_fingerprint:
            chain = await normalize_outgoing_chain(self.session_info, chain, disable_secret_check)
            if chain is None:
                return []
            outgoing_payload.chain = chain
        # 私聊接口不包含引用参数，观察内容始终反映实际的无引用发送状态。
        outgoing_payload.quote = False

        try:
            return_val = await PlatformAPI.send_private_msg(
                self.session_info,
                user_id,
                chain,
            )
        except (asyncio.CancelledError, SystemExit, KeyboardInterrupt):
            raise
        except BaseException:
            await hooks.dispatch_outgoing_result(self, outgoing_payload, ok=False)
            raise
        # 观察入口仅获取快照，正式返回值保持不变。
        await hooks.dispatch_outgoing_result(self, outgoing_payload, ok=bool(return_val), message_ids=return_val or [])
        return return_val

    def as_display(
        self: MessageSession,
        text_only: bool = False,
        element_filter: tuple[type[MessageElement], ...] | None = None,
        connector: str = "\n",
    ) -> str:
        """将消息转换为一般文本格式。

        :param text_only: 是否仅保留纯文本，默认为 False。
        :param element_filter: 元素过滤器，用于过滤消息链中的元素，默认为 None。
        :param connector: 元素之间的连接符，默认为换行符。
        :return: 转换后的字符串。
        """
        messages = self.session_info.messages
        if messages is None:
            return ""
        return messages.to_str(text_only, element_filter=element_filter, connector=connector)

    async def delete(self: MessageSession, reason: str | None = None):
        """删除该消息。

        :param reason: 可选的删除原因。
        """
        await PlatformAPI.delete_message.submit(self.session_info, cast(str, self.session_info.message_id), reason)

    async def handle_error_signal(self: MessageSession):
        """处理错误信号。"""
        await PlatformAPI.error_signal.submit(self.session_info)

    async def hold(self: MessageSession):
        """持久化会话上下文，手动控制会话生命周期以避免会话结束后释放资源。"""
        try:
            await PlatformAPI.hold_context(self.session_info)
        except RpcRemoteError as exc:
            if _is_remote_context_unavailable(exc):
                raise SessionContextUnavailable(str(exc)) from exc
            raise

    async def release(self: MessageSession):
        """手动释放持久化的会话。"""
        await PlatformAPI.release_context(self.session_info)

    async def start_typing(self: MessageSession):
        """在会话中进入输入状态。"""
        await PlatformAPI.start_typing(self.session_info)
        ExecutionLockList.state(self).typing_owner = self

    async def end_typing(self: MessageSession):
        """结束会话中的输入状态。"""
        state = ExecutionLockList.state(self)
        owner = state.typing_owner or self
        state.typing_owner = None
        await PlatformAPI.end_typing(owner.session_info)

    @asynccontextmanager
    async def _typing_paused(self: MessageSession) -> AsyncGenerator[None, None]:
        # 恢复执行时必须沿用最初展示提示的会话。等待获取的回复会话不包含对应的平台提示。
        owner = ExecutionLockList.state(self).typing_owner
        if owner is not None:
            await owner.end_typing()
        try:
            yield
        finally:
            if owner is not None:
                try:
                    await owner.start_typing()
                except Exception:
                    Logger.exception("Failed to restore the typing prompt after waiting.")
