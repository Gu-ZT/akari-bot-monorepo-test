"""更新并重启模块，通过 CLI 执行更新，重启复用既有流程。

实例环境中通过包安装运行，``uv sync`` 用于同步实例虚拟环境，更新流程与 ``~update`` 共用
:func:`delegate_update`。该模块依次完成确认操作与包更新，并根据更新结果确定是否进入重启流程。
"""

import traceback

from akaribot.core.builtins.bot import Bot
from akaribot.core.builtins.message.internal import I18NContext, Plain
from akaribot.core.component import module
from akaribot.core.logger import Logger
from akaribot.modules.core.su_tools.restart import confirm_restart, execute_restart_flow
from akaribot.modules.core.su_tools.update import UpdateOutcome, delegate_update, format_update_report

upds = module(
    "update&restart",
    required_superuser=True,
    alias="u&r",
    base=True,
    exclude_from=["Web"],
    load=Bot.Info.subprocess,
)


def _update_succeeded(outcome: UpdateOutcome | None) -> bool:
    if outcome is None:
        return False
    return outcome.location.path is not None and not outcome.error and outcome.returncode == 0


@upds.command(
    "[--force] {{I18N:core.help.update&restart}}",
    options_desc={"--force": "{I18N:core.help.update&restart.option.force}"},
)
async def _(msg: Bot.MessageSession, force: bool = False):
    if Bot.Info.binary_mode:
        await msg.finish(I18NContext("core.message.update.binary_mode"))
    if not await confirm_restart(msg, force=force):
        await msg.finish()

    outcome: UpdateOutcome | None = None
    try:
        outcome = await delegate_update(force=force, locale=msg.session_info.locale)
        await msg.send_message(Plain(format_update_report(outcome, locale=msg.session_info.locale), disable_joke=True))
    except Exception:
        Logger.critical("Failed to run or report delegated update.")
        Logger.critical(traceback.format_exc())

    if not _update_succeeded(outcome) and not force:
        await msg.finish(I18NContext("core.message.update_restart.aborted"))

    await execute_restart_flow(msg, force=force)
