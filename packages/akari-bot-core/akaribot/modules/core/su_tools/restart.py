import asyncio
import time
import traceback

import orjson

from akaribot.core.api import is_restart_requested, restart
from akaribot.core.builtins.bot import Bot
from akaribot.core.builtins.converter import converter
from akaribot.core.builtins.message.internal import I18NContext
from akaribot.core.component import module
from akaribot.core.logger import Logger

# 重启前等待正在运行的命令自行结束的最长时间（单位为秒）。
RESTART_WAIT_TIMEOUT_SECONDS = 60.0
# 等待期间检查正在运行的命令数量的轮询间隔（单位为秒）。
RESTART_WAIT_POLL_SECONDS = 10.0

rst = module("restart", required_superuser=True, base=True, exclude_from=["Web"], load=Bot.Info.subprocess)

_restart_in_progress = False
_restart_force_event: asyncio.Event | None = None


def write_restart_cache(msg: Bot.MessageSession) -> None:
    """记录发起重启的会话信息，供重启后的 Server 发送重启完成提示。"""
    update = Bot.PrivateData.path / ".cache_restart_author"
    with open(update, "wb") as write_version:
        write_version.write(orjson.dumps(converter.unstructure(msg.session_info)))


async def confirm_restart(msg: Bot.MessageSession, *, force: bool = False) -> bool:
    """在非强制模式下向发送者确认重启操作，确认失败时取消本次重启。

    :param msg: 当前命令会话。
    :param force: 为 ``True`` 时跳过确认直接返回 ``True``。
    :return: 获得确认时返回 ``True``，发送者取消或确认消息发送失败时返回 ``False``。
    """
    if force:
        return True
    try:
        return bool(await msg.wait_confirm(append_instruction=False))
    except Exception:
        Logger.error("Failed to send restart confirmation message, cancelling restart.")
        Logger.error(traceback.format_exc())
        try:
            await msg.send_message(I18NContext("core.message.restart.confirm_failed"))
        except Exception:
            pass
        return False


async def wait_for_restart(
    msg: Bot.MessageSession,
    *,
    timeout: float = RESTART_WAIT_TIMEOUT_SECONDS,
    poll_interval: float = RESTART_WAIT_POLL_SECONDS,
) -> None:
    """轮询等待其他正在运行的命令执行完毕，超时或收到强制重启信号后立即返回。

    :param msg: 当前重启命令的会话对象。
    :param timeout: 最长等待时间（单位为秒）。
    :param poll_interval: 轮询间隔（单位为秒）。
    """
    deadline = time.monotonic() + max(0.0, timeout)
    force_event = _restart_force_event
    while True:
        if force_event is not None and force_event.is_set():
            await msg.send_message(I18NContext("core.message.restart.restarting"))
            return
        active_commands = Bot.ExecutionLockList.count(exclude=msg)
        if active_commands <= 0:
            await msg.send_message(I18NContext("core.message.restart.restarting"))
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            await msg.send_message(I18NContext("core.message.restart.timeout"))
            return
        await msg.send_message(I18NContext("core.message.restart.wait", count=active_commands))
        if force_event is None:
            await asyncio.sleep(min(poll_interval, remaining))
            continue
        try:
            await asyncio.wait_for(force_event.wait(), timeout=min(poll_interval, remaining))
        except TimeoutError:
            continue
        await msg.send_message(I18NContext("core.message.restart.restarting"))
        return


async def execute_restart_flow(msg: Bot.MessageSession, *, force: bool = False) -> None:
    """执行重启流程并防止重复触发，依次完成等待、写入重启缓存与触发服务端重启。

    :param msg: 发起重启的命令会话。
    :param force: 为 ``True`` 时跳过等待，若当前已有重启处于等待状态，则立即转为强制重启。
    """
    global _restart_in_progress, _restart_force_event
    if _restart_in_progress or is_restart_requested():
        if force and not is_restart_requested() and _restart_force_event is not None:
            _restart_force_event.set()
            await msg.finish(I18NContext("core.message.restart.restarting"))
        await msg.finish(I18NContext("core.message.restart.in_progress"))

    _restart_in_progress = True
    _restart_force_event = asyncio.Event()
    try:
        if force:
            await msg.send_message(I18NContext("core.message.restart.restarting"))
        else:
            await wait_for_restart(msg)
        try:
            write_restart_cache(msg)
        except Exception:
            Logger.critical("Failed to write restart info cache, continuing restart.")
            Logger.critical(traceback.format_exc())
        await restart()
    finally:
        if not is_restart_requested():
            _restart_in_progress = False
            _restart_force_event = None


@rst.command("[--force] {{I18N:core.help.restart}}", options_desc={"--force": "{I18N:core.help.restart.force}"})
async def _(msg: Bot.MessageSession, force: bool = False):
    if _restart_in_progress or is_restart_requested():
        await execute_restart_flow(msg, force=force)
        return
    if not await confirm_restart(msg, force=force):
        await msg.finish()
    await execute_restart_flow(msg, force=force)
