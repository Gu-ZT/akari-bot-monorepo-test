"""消息会话的交互式等待、确认口令与睡眠恢复 Mixin。"""

from __future__ import annotations

import asyncio
import sys
from typing import TYPE_CHECKING, Callable, cast

from akaribot.core.builtins.message.chain import Chainable, MessageChain, get_message_chain
from akaribot.core.builtins.message.internal import Button, I18NContext, I18NContextElement
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.core.builtins.session.lock import ExecutionLockList
from akaribot.core.builtins.session.tasks import SessionTaskManager
from akaribot.core.builtins.utils import confirm_command
from akaribot.core.config.base import CoreConfig
from akaribot.core.constants import WaitCancelException
from akaribot.core.logger import Logger
from akaribot.core.queue.contracts import PlatformAPI
from akaribot.core.utils.platform_scope import platform_name_of

if TYPE_CHECKING:
    from .internal import MessageSession


def _quick_confirm() -> bool:
    internal_mod = sys.modules.get("akaribot.core.builtins.session.internal")
    if internal_mod is not None and "quick_confirm" in internal_mod.__dict__:
        return bool(internal_mod.__dict__["quick_confirm"])
    if "quick_confirm" in globals():
        return bool(globals()["quick_confirm"])
    return bool(CoreConfig.quick_confirm)


def _is_confirmation_message(msg: MessageSession) -> bool:
    value = msg.as_display(text_only=True).strip()
    return value in confirm_command or value == "no"


def normalize_confirm_token(session_info: SessionInfo, confirm_token: str | I18NContextElement) -> str:
    """将严格确认的口令规范化为待比对文本，I18N 模板按会话语言解析其占位符。"""
    if isinstance(confirm_token, I18NContextElement):
        return session_info.locale.t(confirm_token.key, **confirm_token.kwargs).strip()
    return confirm_token.strip()


def _is_confirm_token(token: str) -> Callable[[MessageSession], bool]:
    def matcher(msg: MessageSession) -> bool:
        return msg.as_display(text_only=True).strip() == token

    return matcher


def confirm_prompt_key(session_info: SessionInfo) -> str:
    """获取确认提示的文案键，按会话实际具备的快速确认途径选择。

    :param session_info: 会话信息。
    :return: 提示文案的多语言键。
    """
    if session_info.support_button:
        return "message.wait.confirm.prompt.button"
    if session_info.support_reaction and _quick_confirm():
        if platform_name_of(session_info) == "QQ":
            return "message.wait.confirm.prompt.qq"
        return "message.wait.confirm.prompt.reaction"
    return "message.wait.confirm.prompt"


class SessionWaitingMixin:
    """确认等待、后续消息等待、回复等待与执行锁让出恢复 Mixin。"""

    __slots__ = ()

    if TYPE_CHECKING:
        session_info: SessionInfo

    async def _add_confirm_reaction(self: MessageSession, message_id: str | list[str]):
        # QQ 与 QQBot 使用平台内置表情 ID 表示勾选与叉号，其余平台使用 Unicode 符号。
        if self.session_info.support_reaction:
            if platform_name_of(self.session_info) in ["QQ", "QQBot"]:
                await PlatformAPI.add_reaction(self.session_info, message_id, "11093")
                await PlatformAPI.add_reaction(self.session_info, message_id, "10060")
            else:
                await PlatformAPI.add_reaction(self.session_info, message_id, "⭕")
                await PlatformAPI.add_reaction(self.session_info, message_id, "❌")

    async def wait_confirm(
        self: MessageSession,
        message_chain: Chainable | None = None,
        quote: bool = True,
        delete: bool = True,
        timeout: float | None = 120,
        append_instruction: bool = True,
        no_confirm_action: bool = True,
        release_execution_lock: bool = True,
        consume_any_message: bool = False,
        confirm_token: str | I18NContextElement | None = None,
    ) -> bool:
        """一次性模板，用于等待触发对象确认。

        :param message_chain: 需要发送的确认消息，可不填写，默认为通用确认提示。
        :param quote: 是否引用原始消息，默认为 True。
        :param delete: 是否在触发后删除消息，默认为 True。
        :param timeout: 超时时间（秒），默认为 120 秒。
        :param append_instruction: 是否在发送的消息中附加提示，默认为 True。
        :param no_confirm_action: 在 `no_confirm` 配置项启用后的默认行为，默认为 True。
        :param release_execution_lock: 等待期间是否释放执行锁。Union 合并在双方建立
                                       预留范围后必须保持锁，避免冲突选择期间重新并发。
        :param consume_any_message: 是否将下一条任意消息作为否定结果取走。为 False 时仅取走确认词。
        :param confirm_token: 要求原样回复的口令，传入非 None 值时启用严格确认模式。
        :return: 收到确认词时返回 True，否则返回 False。
        :raises WaitCancelException: 超时、等待被取消或无法重新获取执行锁时抛出。
        """
        strict_mode = confirm_token is not None
        if CoreConfig.no_confirm and not strict_mode:
            return no_confirm_action
        released_lease = ExecutionLockList.release(self) if release_execution_lock else False
        async with self._typing_paused():
            if message_chain:
                chain = get_message_chain(self.session_info, message_chain)
            else:
                chain = MessageChain.assign(I18NContext("core.message.confirm"))
            token = normalize_confirm_token(self.session_info, confirm_token) if strict_mode else None
            # 合并转发消息无法追加提示行，此时跳过。
            if isinstance(chain, MessageChain):
                if strict_mode:
                    chain.append(I18NContext("message.wait.confirm.prompt.strict", token=token))
                elif append_instruction:
                    chain.append(I18NContext(confirm_prompt_key(self.session_info)))

            if (
                not strict_mode
                and self.session_info.support_button
                and isinstance(chain, MessageChain)
                and _quick_confirm()
            ):
                chain.append(Button(self.session_info.locale.t("message.button.yes"), "confirm_yes"))
                chain.append(Button(self.session_info.locale.t("message.button.no"), "confirm_no"))

            if token is not None:
                matcher = _is_confirm_token(token)
            else:
                matcher = None if consume_any_message else _is_confirmation_message
            send = None
            flag = asyncio.Event()
            SessionTaskManager.add_task(
                self,
                flag,
                timeout=timeout,
                task_type="wait",
                matcher=matcher,
            )
            try:
                # 等待任务必须在跨进程发送提示前准备就绪，平台端可能已展示消息并收到确认回复，
                # 而发送操作的结果尚未返回至 Server 端。
                send = await self.send_message(chain, quote)
                if _quick_confirm() and not strict_mode and not self.session_info.support_button:
                    await self._add_confirm_reaction(cast(str | list[str], send.message_id))
                await asyncio.wait_for(flag.wait(), timeout=timeout)
            except asyncio.TimeoutError:
                if send and delete:
                    await send.delete()
                raise WaitCancelException
            finally:
                task_info = SessionTaskManager.remove_task(self)
            result = task_info.get("result") if task_info else None
            if result:
                if send and delete:
                    await send.delete()
                # 严格确认的匹配器已限定为与口令完全一致，匹配即判定通过。
                confirmed = True if strict_mode else result.as_display(text_only=True) in confirm_command
                if released_lease and not await ExecutionLockList.acquire(self, wait=True):
                    raise WaitCancelException
                return confirmed
            raise WaitCancelException

    async def wait_next_message(
        self: MessageSession,
        message_chain: Chainable | None = None,
        quote: bool = True,
        delete: bool = False,
        timeout: float | None = 120,
        append_instruction: bool = True,
    ) -> MessageSession:
        """一次性模板，用于等待触发对象的下一条消息。

        :param message_chain: 需要发送的提示消息，可不填写。
        :param quote: 是否引用原始消息，默认为 True。
        :param delete: 是否在触发后删除消息，默认为 False。
        :param timeout: 超时时间（秒），默认为 120 秒。
        :param append_instruction: 是否在发送的消息中附加提示，默认为 True。
        :return: 用户下一条消息的 MessageSession 对象。
        :raises WaitCancelException: 超时、等待被取消或无法重新获取执行锁时抛出。
        """
        send = None
        released_lease = ExecutionLockList.release(self)
        async with self._typing_paused():
            flag = asyncio.Event()
            SessionTaskManager.add_task(self, flag, timeout=timeout, task_type="wait_next", allow_fallthrough=True)
            task_info = None
            try:
                if message_chain:
                    chain = get_message_chain(self.session_info, message_chain)
                    # 合并转发消息无法追加提示行，此时跳过。
                    if append_instruction and isinstance(chain, MessageChain):
                        chain.append(I18NContext("message.wait.next_message.prompt"))
                    send = await self.send_message(chain, quote)
                await asyncio.wait_for(flag.wait(), timeout=timeout)
            except asyncio.TimeoutError:
                if send and delete:
                    await send.delete()
                raise WaitCancelException
            finally:
                task_info = SessionTaskManager.remove_task(self)
            result = task_info.get("result") if task_info else None
            if send and delete:
                await send.delete()
            if result:
                if released_lease and not await ExecutionLockList.acquire(self, wait=True):
                    raise WaitCancelException
                return result
            raise WaitCancelException

    async def wait_anyone(
        self: MessageSession,
        message_chain: Chainable | None = None,
        quote: bool = False,
        delete: bool = False,
        timeout: float | None = 120,
    ) -> MessageSession:
        """一次性模板，用于等待触发对象所属场景内任意成员的消息。

        :param message_chain: 需要发送的消息，可不填写。
        :param quote: 是否引用原始消息，默认为 False。
        :param delete: 是否在触发后删除消息，默认为 False。
        :param timeout: 超时时间（秒），默认为 120 秒。
        :return: 任意用户发送的消息的 MessageSession 对象。
        :raises WaitCancelException: 超时、等待被取消或无法重新获取执行锁时抛出。
        """
        send = None
        released_lease = ExecutionLockList.release(self)
        async with self._typing_paused():
            flag = asyncio.Event()
            SessionTaskManager.add_task(
                self,
                flag,
                all_=True,
                timeout=timeout,
                task_type="wait_anyone",
                allow_fallthrough=True,
            )
            task_info = None
            try:
                if message_chain:
                    chain = get_message_chain(self.session_info, message_chain)
                    send = await self.send_message(chain, quote)
                await asyncio.wait_for(flag.wait(), timeout=timeout)
            except asyncio.TimeoutError:
                if send and delete:
                    await send.delete()
                raise WaitCancelException
            finally:
                task_info = SessionTaskManager.remove_task(self, all_=True)
            if task_info and "result" in task_info:
                if send and delete:
                    await send.delete()
                if released_lease and not await ExecutionLockList.acquire(self, wait=True):
                    raise WaitCancelException
                return task_info["result"]
            raise WaitCancelException

    async def wait_reply(
        self: MessageSession,
        message_chain: Chainable,
        quote: bool = True,
        delete: bool = False,
        timeout: float | None = 120,
        all_: bool = False,
        append_instruction: bool = True,
    ) -> MessageSession:
        """一次性模板，用于等待触发对象回复消息。

        :param message_chain: 需要发送的消息。
        :param quote: 是否引用原始消息，默认为 True。
        :param delete: 是否在触发后删除消息，默认为 False。
        :param timeout: 超时时间（秒），默认为 120 秒。
        :param all_: 是否等待任意用户的回复，默认为 False（仅等待触发者）。
        :param append_instruction: 是否在发送的消息中附加提示，默认为 True。
        :return: 用户回复消息的 MessageSession 对象。
        :raises WaitCancelException: 超时、等待被取消或无法重新获取执行锁时抛出。
        """
        if not self.session_info.support_quote:
            chain = get_message_chain(self.session_info, message_chain)
            if append_instruction and isinstance(chain, MessageChain):
                chain.append(I18NContext("message.wait.next_message.prompt"))
            if all_:
                return await self.wait_anyone(chain, False, delete, timeout)
            return await self.wait_next_message(chain, False, delete, timeout, False)

        released_lease = ExecutionLockList.release(self)
        async with self._typing_paused():
            chain = get_message_chain(self.session_info, message_chain)
            if append_instruction and isinstance(chain, MessageChain):
                chain.append(I18NContext("message.wait.reply.prompt"))
            send = None
            flag = asyncio.Event()
            SessionTaskManager.add_task(self, flag, all_=all_, reply_pending=True, timeout=timeout)
            try:
                async with asyncio.timeout(timeout):
                    send = await self.send_message(chain, quote)
                    if not send.message_id or not SessionTaskManager.set_task_reply(self, send.message_id, all_=all_):
                        raise WaitCancelException
                    await flag.wait()
            except TimeoutError:
                pass
            finally:
                task_info = SessionTaskManager.remove_task(self, all_=all_)
                if send and delete:
                    try:
                        await send.delete()
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        Logger.exception("Failed to delete a wait_reply prompt.")
            result = task_info.get("result") if task_info else None
            if result:
                if released_lease and not await ExecutionLockList.acquire(self, wait=True):
                    raise WaitCancelException
                return result
            raise WaitCancelException

    async def sleep(self: MessageSession, s: float):
        """暂停执行指定的秒数。

        :param s: 暂停时长（秒）。
        """
        released_lease = ExecutionLockList.release(self)
        await asyncio.sleep(s)
        if released_lease and not await ExecutionLockList.acquire(self, wait=True):
            raise WaitCancelException
