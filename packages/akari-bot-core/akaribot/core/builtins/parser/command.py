"""命令解析模块，解析和处理用户命令。"""

from contextlib import contextmanager
from contextvars import ContextVar
import re
import traceback
from typing import TYPE_CHECKING, Any
import weakref

from akaribot.core.builtins.bot.accessor import get_bot
from akaribot.core.config.base import BaseConfig, CoreConfig
from akaribot.core.constants.exceptions import InvalidCommandFormatError
from akaribot.core.i18n import Locale
from akaribot.core.logger import Logger
from akaribot.core.types import Module
from .args import (
    ArgumentPattern,
    ChoicePattern,
    CommandToken,
    DescPattern,
    Template,
    parse_argv,
    templates_to_str,
)

if TYPE_CHECKING:
    from akaribot.core.builtins.bot import Bot

_CN_QUOTE_PATTERN = re.compile(r"[“”]")

_QUOTE_CHARS = ('"', "'")

# 按模块命令集合缓存静态模板表，避免每次构造 CommandParser 都重建字典与去重选项。
_template_table_cache: dict[int, tuple[weakref.ref, tuple, dict[tuple, tuple[dict, dict, list]]]] = {}
# 单条消息处理周期内的命令解析结果缓存，由 parser() 建立并在退出时重置。
_message_parse_cache: ContextVar[dict[tuple, tuple[bool, Any, tuple[str, ...]]] | None] = ContextVar(
    "command_message_parse_cache", default=None
)


def _command_set_signature(command_set) -> tuple:
    return tuple(
        (
            id(meta),
            meta.load,
            meta.priority,
            meta.required_superuser,
            meta.required_base_superuser,
            meta.required_admin,
            len(meta.command_template) if meta.command_template else 0,
            tuple(meta.available_for),
            tuple(meta.exclude_from),
            len(meta.options_desc) if meta.options_desc else 0,
        )
        for meta in command_set
    )


def _build_template_table(matches) -> tuple[dict, dict, list]:
    command_templates = {}
    raw_options_desc = {}
    for match in matches:
        if match.command_template:
            for m in match.command_template:
                command_templates[m] = {"priority": match.priority, "meta": match}
                if not any(
                    isinstance(arg, ArgumentPattern) or (isinstance(arg, ChoicePattern) and not arg.optional)
                    for arg in m.args
                ) and not command_templates.get("", False):
                    command_templates[""] = {"priority": match.priority, "meta": match}
        else:
            command_templates[""] = {"priority": match.priority, "meta": match}

        if match.options_desc:
            for m in match.options_desc:
                raw_options_desc[m] = match.options_desc[m]

    seen_values = set()
    deduped_options_desc = {}
    for k, v in raw_options_desc.items():
        if v not in seen_values:
            deduped_options_desc[k] = v
            seen_values.add(v)

    # 预计算过滤后的 args 列表（排除空字符串占位符），避免每次 parse 重建。
    filtered_args: list[Template] = [a for a in command_templates if isinstance(a, Template)]
    return command_templates, deduped_options_desc, filtered_args


def _evict_template_table(owner_ref: weakref.ref, key_id: int) -> None:
    current = _template_table_cache.get(key_id)
    if current is not None and current[0] is owner_ref:
        _template_table_cache.pop(key_id, None)


def _resolve_template_table(
    args: Module,
    *,
    has_msg: bool,
    target_from: str | None,
    show_required_superuser: bool,
    show_required_base_superuser: bool,
    show_required_admin: bool,
) -> tuple[dict, dict, list]:
    command_list = args.command_list
    signature = _command_set_signature(command_list.set)
    variant_key = (
        has_msg,
        target_from,
        show_required_superuser,
        show_required_base_superuser,
        show_required_admin,
    )
    key_id = id(command_list)
    entry = _template_table_cache.get(key_id)
    if entry is not None and entry[0]() is command_list and entry[1] == signature:
        cached = entry[2].get(variant_key)
        if cached is not None:
            return cached
        variants = entry[2]
        can_cache = True
    else:
        variants = {}
        try:
            owner_ref = weakref.ref(command_list, lambda ref, k=key_id: _evict_template_table(ref, k))
        except TypeError:
            can_cache = False
        else:
            _template_table_cache[key_id] = (owner_ref, signature, variants)
            can_cache = True

    matches = (
        command_list.set
        if not has_msg
        else command_list.get(
            target_from,
            show_required_superuser=show_required_superuser,
            show_required_base_superuser=show_required_base_superuser,
            show_required_admin=show_required_admin,
        )
    )
    table = _build_template_table(matches)
    if can_cache:
        variants[variant_key] = table
    return table


def _split_command(command: str) -> list[CommandToken]:
    # 与标准 shell 不同，仅当整段参数被一对匹配引号包裹时引号才作分组符号去除，例如 `'"multi word"'`
    # 得到 `['multi word']`，而 `'a"b"c'` 与 `'"a b'` 原样保留。选项的内联值例外，
    # `'--lang="zh cn"'` 中的引号紧跟在 `=` 之后，同样作为分组符号。
    split_command = []
    index = 0
    length = len(command)
    gap = ""
    while index < length:
        if command[index].isspace():
            gap_start = index
            while index < length and command[index].isspace():
                index += 1
            gap += command[gap_start:index]
            continue

        quote = command[index]
        if quote in _QUOTE_CHARS:
            end = command.find(quote, index + 1)
            if end != -1 and (end + 1 == length or command[end + 1].isspace()):
                split_command.append(CommandToken(command[index + 1 : end], gap))
                gap = ""
                index = end + 1
                continue

        # 选项内联值中紧跟在 `=` 后的匹配引号同样作为分组符号。
        token = []
        end = index
        while end < length and not command[end].isspace():
            char = command[end]
            if char in _QUOTE_CHARS and end > index and command[end - 1] == "=" and command[index] == "-":
                quote_end = command.find(char, end + 1)
                if quote_end != -1 and (quote_end + 1 == length or command[quote_end + 1].isspace()):
                    token.append(command[index:end])
                    token.append(command[end + 1 : quote_end])
                    index = quote_end + 1
                    break
            end += 1
        else:
            token.append(command[index:end])
            index = end

        split_command.append(CommandToken("".join(token), gap))
        gap = ""

    return split_command


class CommandParser:
    """命令解析器，根据模块定义的命令模板解析并验证输入命令，支持多种命令格式与权限过滤。

    属性说明：
        - `command_prefixes`：命令前缀列表。
        - `module_name`：模块名称。
        - `origin_template`：原始命令模板。
        - `msg`：可选的消息会话对象。
        - `args`：命令模板字典。
        - `options_desc`：选项描述字典。
    """

    def __init__(
        self,
        args: Module,
        command_prefixes: list,
        module_name=None,
        msg: "Bot.MessageSession | None" = None,
        is_superuser: bool | None = None,
        is_admin: bool | None = None,
        include_restricted: bool = False,
    ):
        """初始化命令解析器。

        :param args: 包含命令定义的模块对象。
        :param command_prefixes: 命令前缀列表。
        :param module_name: 模块名称。
        :param msg: 用于权限检查的消息会话对象。
        :param is_superuser: 是否为超级用户，为 None 时从会话自动检测。
        :param is_admin: 是否为场景管理员。为 None 时不过滤管理员命令，
            传入布尔值时按该值过滤 ``required_admin`` 命令，供帮助文档按权限展示。
        :param include_restricted: 是否保留当前会话无权使用的命令。执行命令时保留并交由
            ``COMMAND_BEFORE_EXECUTE`` 判定权限，帮助展示与可用性判断时过滤。
        """
        self.command_prefixes = command_prefixes

        self.module_name = module_name

        # 仅用于读取，直接复用原始模块模板定义。
        self.origin_template = args

        self.msg: "Bot.MessageSession | None" = msg

        if self.msg:
            self.lang = self.msg.session_info.locale
        else:
            default_locale = BaseConfig.default_locale
            self.lang = Locale(default_locale)

        if include_restricted:
            show_required_superuser = True
            show_required_base_superuser = True
            show_required_admin = True
        else:
            if is_superuser is None:
                is_superuser = self.msg.check_super_user() if self.msg else False

            is_base_superuser = (
                (self.msg.session_info.sender_id in get_bot().base_superuser_list) if self.msg else False
            )
            show_required_superuser = is_superuser
            show_required_base_superuser = is_base_superuser
            show_required_admin = True if is_admin is None else (is_admin or is_superuser)

        self.args: dict[Template | str, dict]
        self.args, self.options_desc, self._filtered_args = _resolve_template_table(
            args,
            has_msg=bool(self.msg),
            target_from=self.msg.session_info.target_from if self.msg else None,
            show_required_superuser=show_required_superuser,
            show_required_base_superuser=show_required_base_superuser,
            show_required_admin=show_required_admin,
        )

    def return_formatted_help_doc(self, locale=None) -> str:
        """生成格式化的帮助文档字符串。"""

        if not self.args:
            return ""

        if locale:
            # 切换语言渲染仍需要保留会话的术语作用域，因此使用生成接口而非新建 Locale。
            locale = self.lang.with_locale(locale)
        else:
            locale = self.lang

        format_args = templates_to_str(self._filtered_args, with_desc=True)

        args_lst = []
        if not format_args and "" in self.args:
            args_lst.append(f"{self.command_prefixes[0]}{self.module_name}")
        for x in format_args:
            x = locale.t_str(x, locale_failed_prompt=False)
            x = f"{self.command_prefixes[0]}{self.module_name} {x}"
            args_lst.append(x)
        args = "\n".join(y for y in args_lst)

        if self.options_desc:
            options_desc_fmtted = []
            for m, desc in self.options_desc.items():
                desc = locale.t_str(desc, locale_failed_prompt=False)
                options_desc_fmtted.append(f"{m} - {desc}")
            args += f"\n{locale.t('core.help.options')}\n" + "\n".join(options_desc_fmtted)
        return args

    def return_json_help_doc(self, locale=None) -> dict:
        """生成结构化的 JSON 格式帮助文档，便于前端或 API 客户端使用。

        返回格式示例：
        ```json
        {
            "args": [
                {
                    "args": "~aaa <keyword>",
                    "desc": "简介 1"
                },
                {
                    "args": "~aaa bbb <keyword> [mode]",
                    "desc": "简介 2"
                }
            ],
            "options": [
                {"-o": "简介 3"},
            ]
        }
        ```

        :param locale: 语言代码，为 None 时使用会话默认语言。
        :return: 包含 `args` 和 `options` 的字典。
        """
        if not self.args:
            return {}

        if locale:
            # 切换语言渲染仍需要保留会话的术语作用域，因此使用生成接口而非新建 Locale。
            locale = self.lang.with_locale(locale)
        else:
            locale = self.lang

        format_args = templates_to_str(self._filtered_args, with_desc=True)

        args_list = []

        if not format_args and "" in self.args:
            args_list.append({"args": f"{self.command_prefixes[0]}{self.module_name}", "desc": ""})

        for x in format_args:
            desc = ""

            # 尝试匹配纯描述格式 "- {I18N:...}"。
            match = re.fullmatch(r"- (\{I18N:.*?\})", x)
            if match:
                x = ""
                desc = locale.t_str(match.group(1), locale_failed_prompt=False)
            else:
                # 尝试匹配 "command - {I18N:...}" 命令与描述格式。
                match = re.search(r" - (\{I18N:.*?\})$", x)
                if match:
                    x = x[: match.start()]
                    desc = locale.t_str(match.group(1), locale_failed_prompt=False)

            args_list.append({"args": f"{self.command_prefixes[0]}{self.module_name} {x}", "desc": desc})

        options_desc_fmtted = []
        if self.options_desc:
            for m, desc in self.options_desc.items():
                desc = locale.t_str(desc, locale_failed_prompt=False)
                options_desc_fmtted.append({m: desc})

        return {"args": args_list, "options": options_desc_fmtted}

    def parse(self, command):
        """解析命令字符串并匹配对应的命令模板与参数。

        示例：
        - 输入："search python -t recent"
        - 输出：(CommandMeta, {"keyword": "python", "-t": "recent"})

        :param command: 不包含前缀的完整命令字符串。
        :return: `(CommandMeta, 参数字典)` 元组，无参数时第二项为 None，无命令模板时返回 None。
        :raises InvalidCommandFormatError: 命令格式不正确或无法匹配任何模板时抛出。
        """
        if not self.args:
            return None

        # 将中文弯引号转换为英文双引号，以兼容中文输入法。
        command = _CN_QUOTE_PATTERN.sub('"', command)

        if self.msg is not None:
            self.msg.parsed_choices = []

        split_command = _split_command(command)

        Logger.trace("splited command: " + str(split_command))

        try:
            if not self.origin_template.command_list.set:
                if len(split_command) == 1:
                    return None, None
            else:
                if len(split_command) == 1:
                    if "" in self.args:
                        return self.args[""]["meta"], None

                    for arg in (key for key in self.args if isinstance(key, Template)):
                        if len(arg.args) == 1 and isinstance(arg.args[0], DescPattern):
                            return self.args[arg]["meta"], None

                    raise InvalidCommandFormatError

                # 跳过首项命令名称，将其后的参数列表传入 parse_argv。
                base_match = parse_argv(split_command[1:], self._filtered_args)

                if self.msg is not None:
                    self.msg.parsed_choices = base_match.choices

                return (
                    self.args[base_match.original_template]["meta"],
                    base_match.args,
                )

        except InvalidCommandFormatError:
            if CoreConfig.debug:
                traceback.print_exc()
            raise InvalidCommandFormatError


@contextmanager
def command_parse_cache_scope():
    """在单条消息处理周期内启用命令解析缓存，退出时自动清理。"""
    token = _message_parse_cache.set({})
    try:
        yield
    finally:
        _message_parse_cache.reset(token)


def _clone_parse_result(parsed):
    if not parsed:
        return parsed
    meta, parsed_args = parsed
    if isinstance(parsed_args, dict):
        cloned_args = {
            key: dict(val) if isinstance(val, dict) else (list(val) if isinstance(val, list) else val)
            for key, val in parsed_args.items()
        }
        return meta, cloned_args
    return meta, parsed_args


def parse_command_for_message(
    msg: "Bot.MessageSession",
    module: Module,
    command_first_word: str,
    *,
    include_restricted: bool = True,
):
    """解析当前消息匹配的命令模板，在单条消息处理周期内复用解析结果。"""
    cache = _message_parse_cache.get()
    cache_key = None
    if cache is not None:
        if include_restricted:
            perm_key = (True, True)
        else:
            is_superuser = msg.check_super_user()
            is_base_superuser = msg.session_info.sender_id in get_bot().base_superuser_list
            perm_key = (bool(is_superuser), bool(is_base_superuser))
        cache_key = (
            id(msg),
            id(module),
            command_first_word,
            msg.trigger_msg,
            include_restricted,
            msg.session_info.target_from,
            perm_key,
            _command_set_signature(module.command_list.set),
        )
        cached = cache.get(cache_key)
        if cached is not None:
            ok, parsed, choices = cached
            msg.parsed_choices = list(choices)
            if not ok:
                raise InvalidCommandFormatError
            return _clone_parse_result(parsed)

    command_parser = CommandParser(
        module,
        msg=msg,
        module_name=command_first_word,
        command_prefixes=msg.session_info.prefixes,
        include_restricted=include_restricted,
    )
    try:
        parsed = command_parser.parse(msg.trigger_msg)
    except InvalidCommandFormatError:
        if cache is not None and cache_key is not None:
            cache[cache_key] = (False, None, ())
        raise
    if cache is not None and cache_key is not None:
        choices = tuple(getattr(msg, "parsed_choices", None) or ())
        cache[cache_key] = (True, _clone_parse_result(parsed), choices)
    return parsed


def _parsed_command_meta(msg: "Bot.MessageSession", module: Module, command_first_word: str):
    try:
        parsed = parse_command_for_message(msg, module, command_first_word, include_restricted=True)
    except InvalidCommandFormatError:
        return None
    if not parsed or not parsed[0]:
        return None
    return parsed[0]


def command_allows_without_enable(msg: "Bot.MessageSession", module: Module, command_first_word: str) -> bool:
    """判断当前消息匹配的命令是否无需场景启用即可执行。

    :param msg: 触发命令的消息会话，``trigger_msg`` 必须已移除前缀。
    :param module: 匹配的模块。
    :param command_first_word: 解析后的命令首词（模块名称）。
    :return: 匹配模板且该命令 ``available_without_enable`` 为 True 时返回 True。
    """
    return bool(getattr(_parsed_command_meta(msg, module, command_first_word), "available_without_enable", False))


def command_allows_parallel(msg: "Bot.MessageSession", module: Module, command_first_word: str) -> bool:
    """判断当前消息匹配的命令是否允许跳过执行锁并行执行。

    :param msg: 触发命令的消息会话，``trigger_msg`` 必须已移除前缀。
    :param module: 匹配的模块。
    :param command_first_word: 解析后的命令首词（模块名称）。
    :return: 匹配模板且该命令 ``parallel`` 为 True 时返回 True。
    """
    return bool(getattr(_parsed_command_meta(msg, module, command_first_word), "parallel", False))
