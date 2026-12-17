import re
from typing import TYPE_CHECKING

from akaribot.core.builtins.message.internal import ActionText, I18NContext
from akaribot.core.builtins.parser.command import CommandParser
from akaribot.core.builtins.parser.hooks import HookPoint, dispatch_parser_hook
from akaribot.core.builtins.parser.message import _build_command_kwargs, _confirm_long_regex_message
from akaribot.core.builtins.session.tasks import SessionTaskManager
from akaribot.core.constants.exceptions import SessionFinished
from akaribot.core.config.base import CoreConfig
from akaribot.core.exports import exports
from akaribot.core.loader import ModulesManager
from akaribot.core.logger import Logger
from akaribot.core.module_runtime import ModuleRuntimeManager
from akaribot.core.types import Module
from akaribot.core.types.module.component_meta import CommandMeta
from akaribot.core.utils.func import normalize_space

if TYPE_CHECKING:
    from akaribot.core.builtins.bot import Bot


async def parser(msg: "Bot.MessageSession"):
    await msg.session_info.refresh_info()

    if await SessionTaskManager.check(msg):
        return msg
    modules = ModulesManager.return_modules_list()

    msg.trigger_msg = normalize_space(msg.as_display())
    await dispatch_parser_hook(HookPoint.MESSAGE_NORMALIZED, msg)
    if len(msg.trigger_msg) == 0:
        return

    disable_prefix, in_prefix_list = _get_prefixes(msg)

    if in_prefix_list or disable_prefix:
        command_first_word = await _process_command(msg, modules, disable_prefix, in_prefix_list)

        if command_first_word in modules:
            await _execute_module(msg, modules, command_first_word)
            return msg
        # 带有命令前缀但未匹配任何模块命令时，返回不匹配（适用于单元测试）。
        return None

    if _should_skip_regex(msg.trigger_msg):
        return None
    if not await _confirm_long_regex_message(msg, modules):
        return msg
    # 匹配到任一正则表达式时，在 _execute_regex 中调用对应函数并抛出 SessionFinished。
    await _execute_regex(msg, modules)
    # 未匹配任何正则表达式时，返回不匹配（适用于单元测试）。
    return None


def _get_prefixes(msg: "Bot.MessageSession"):
    disable_prefix = False
    if msg.session_info.prefixes:
        if "" in msg.session_info.prefixes:
            disable_prefix = True
    display_prefix = ""
    in_prefix_list = False
    for cp in msg.session_info.prefixes:
        if msg.trigger_msg.startswith(cp):
            display_prefix = cp
            in_prefix_list = True
            break
    if in_prefix_list or disable_prefix:
        if len(msg.trigger_msg) <= 1 or msg.trigger_msg[:2] == "~~":  # 排除 ~~xxx~~ 的情况。
            return False, False
        if in_prefix_list:
            msg.session_info.prefixes.remove(display_prefix)
            msg.session_info.prefixes.insert(0, display_prefix)

    return disable_prefix, in_prefix_list


def _should_skip_regex(trigger_msg: str) -> bool:
    prefixes = tuple(prefix for prefix in CoreConfig.regex_disable_prefix if isinstance(prefix, str) and prefix)
    return bool(prefixes) and trigger_msg.startswith(prefixes)


async def _process_command(msg: "Bot.MessageSession", modules, disable_prefix, in_prefix_list):
    if disable_prefix and not in_prefix_list:
        command = msg.trigger_msg
    else:
        command = msg.trigger_msg[len(msg.session_info.prefixes[0]) :]

    command = command.strip()
    words = list(re.finditer(r"\S+", command))
    command_split: list = [word.group(0) for word in words]
    if not command_split:
        return ""
    msg.command_original_word = command_split[0]

    not_alias = False
    cm = ""
    for module_name in modules:
        if command_split[0] == module_name:
            not_alias = True
            cm = module_name
            break

    alias_list = []
    for alias, _ in ModulesManager.modules_aliases.items():
        alias_words = alias.split(" ")
        cmd_words = command_split

        if not not_alias:
            if cmd_words[: len(alias_words)] == alias_words:
                alias_list.append(alias)
        else:
            if alias.startswith(cm):
                if cmd_words[: len(alias_words)] == alias_words:
                    alias_list.append(alias)

    if alias_list:
        max_alias = str(max(alias_list, key=len))
        real_name = ModulesManager.modules_aliases[max_alias]
        alias_word_count = len(max_alias.split(" "))
        command = real_name + command[words[alias_word_count - 1].end() :]

    msg.trigger_msg = command
    return command.split()[0]


async def _execute_module(msg: "Bot.MessageSession", modules, command_first_word):
    module: Module = modules[command_first_word]
    if not module.command_list.set:
        if module.unsupported_reason(msg.session_info):
            return
        if module.desc:
            desc = [I18NContext("parser.module.desc", desc=msg.session_info.locale.t_str(module.desc))]
            if command_first_word not in msg.session_info.enabled_modules:
                desc.append(
                    I18NContext(
                        "parser.module.disabled.prompt",
                        module=command_first_word,
                        cmd=ActionText(f"{msg.session_info.prefixes[0]}enable {command_first_word}"),
                    )
                )
            await msg.send_message(desc)
        else:
            await msg.send_message(I18NContext("error.module.unbound", module=command_first_word))
        return

    none_templates = True
    for func in module.command_list.get(msg.session_info.target_from):
        if func.command_template:
            none_templates = False
    if not none_templates:
        executed = await _execute_module_command(msg, module, command_first_word)
        if executed:
            raise SessionFinished  # if not using msg.finish
    msg.parsed_msg = None
    for func in module.command_list.set:
        if not func.command_template:
            if hasattr(msg, "_casetest_target") and func.function is not msg._casetest_target:
                continue
            if msg.session_info.typing_prompt_enabled:
                await msg.start_typing()
            async with ModuleRuntimeManager.use(module.module_name):
                await func.function(msg)
            raise SessionFinished  # if not using msg.finish


async def _execute_regex(msg: "Bot.MessageSession", modules):
    for m in modules:
        if modules[m].regex_list.set:
            regex_module: Module = modules[m]

            for rfunc in regex_module.regex_list.set:
                matched = False
                trigger_msg = msg.as_display(text_only=rfunc.text_only, element_filter=rfunc.element_filter)
                if rfunc.mode.upper() in ["M", "MATCH"]:
                    msg.matched_msg = re.match(rfunc.pattern, trigger_msg, flags=rfunc.flags)
                    if msg.matched_msg:
                        matched = True
                elif rfunc.mode.upper() in ["A", "FINDALL"]:
                    msg.matched_msg = tuple(set(re.findall(rfunc.pattern, trigger_msg, flags=rfunc.flags)))
                    if msg.matched_msg:
                        matched = True

                if matched:
                    if hasattr(msg, "_casetest_target") and rfunc.function is not msg._casetest_target:
                        continue
                    async with ModuleRuntimeManager.use(regex_module.module_name):
                        await rfunc.function(msg)
                    raise SessionFinished  # if not using msg.finish


async def _execute_module_command(msg: "Bot.MessageSession", module, command_first_word):
    bot: "Bot" = exports["Bot"]
    command_parser = CommandParser(
        module, msg=msg, module_name=command_first_word, command_prefixes=msg.session_info.prefixes
    )
    parsed_msg = command_parser.parse(msg.trigger_msg)
    command: CommandMeta = parsed_msg[0]
    msg.parsed_msg = parsed_msg[1]
    Logger.trace("Parsed message: " + str(msg.parsed_msg))

    if hasattr(msg, "_casetest_target") and command.function is not msg._casetest_target:
        return False

    kwargs = _build_command_kwargs(command, msg, bot)

    async with ModuleRuntimeManager.use(module.module_name):
        await parsed_msg[0].function(**kwargs)
    return True


__all__ = ["parser"]
