"""更新并重启模块，更新交由 CLI 执行，重启复用既有流程。

实例环境中通过包安装运行，``uv sync`` 用于同步实例虚拟环境，更新流程与 ``~update`` 共用
:func:`delegate_update`。该模块负责重启编排，依次完成确认、写入重启缓存与调用 :func:`restart`。
"""

import time
import traceback

from akaribot.core.builtins.bot import Bot
from akaribot.core.builtins.message.internal import I18NContext, Plain
from akaribot.core.component import module
from akaribot.core.logger import Logger
from akaribot.core.server.terminate import restart
from akaribot.modules.core.su_tools.restart import restart_time, wait_for_restart, write_restart_cache
from akaribot.modules.core.su_tools.update import delegate_update, format_update_report

upds = module(
    "update&restart",
    required_superuser=True,
    alias="u&r",
    base=True,
    exclude_from=["Web"],
    load=Bot.Info.subprocess,
)


@upds.command(
    "[--force] {{I18N:core.help.update&restart}}",
    options_desc={"--force": "{I18N:core.help.update&restart.option.force}"},
)
async def _(msg: Bot.MessageSession, force: bool = False):
    if Bot.Info.binary_mode:
        await msg.finish(I18NContext("core.message.update.binary_mode"))
    if force:
        await msg.send_message(I18NContext("core.message.restart.restarting"))
    else:
        try:
            if not await msg.wait_confirm(append_instruction=False):
                await msg.finish()
            else:
                if not restart_time:
                    restart_time.append(time.time())
                await wait_for_restart(msg)
        except Exception:
            Logger.critical("Failed to send restart confirmation message, perhaps bug? Force restart...")
            Logger.critical(traceback.format_exc())
    try:
        restart_time.append(time.time())
        write_restart_cache(msg)
    except Exception:
        Logger.critical("Failed to write restart info cache, perhaps bug? Continue...")
        Logger.critical(traceback.format_exc())
    try:
        outcome = await delegate_update(force=force)
        await msg.send_message(Plain(format_update_report(outcome), disable_joke=True))
    except Exception:
        Logger.critical("Failed to send update result message, perhaps bug? Continue...")
        Logger.critical(traceback.format_exc())
    await restart()
