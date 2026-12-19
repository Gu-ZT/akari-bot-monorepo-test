"""参数解析模块，定义命令参数的模式与匹配结果。"""

import re
import traceback

from collections.abc import Sequence
from typing import cast

from akaribot.core.constants.exceptions import InvalidTemplatePattern, InvalidCommandFormatError

# 命令模板解析允许的最大嵌套深度，用于防止无限递归。
MAX_NEST_DEPTH = 10


class CommandToken(str):
    # 保留 token 之间的原始空白，末尾值参数才能还原换行。
    gap: str

    def __new__(cls, value: str, gap: str = " "):
        token = super().__new__(cls, value)
        token.gap = gap
        return token


class ArgumentPattern:
    """参数模式类，表示命令中的一个参数占位符。

    :param name: 参数名，用于在匹配结果中标识和引用该参数。
    """

    def __init__(self, name):
        self.name = name

    def __str__(self):
        return f'ArgumentPattern("{self.name}")'

    def __repr__(self):
        return self.__str__()


class DescPattern:
    """描述模式类，用于在命令模板中添加文本描述。

    :param text: 描述文本。
    """

    def __init__(self, text: str):
        self.text = text

    def __str__(self):
        return f'DescPattern("{self.text}")'

    def __repr__(self):
        return self.__str__()


class Template:
    """命令模板类，定义命令的完整参数结构。

    :param args: 参数模式列表，可包含 ArgumentPattern、OptionalPattern、ChoicePattern 与 DescPattern。
    :param priority: 匹配优先级，数值越大优先级越高。
    """

    def __init__(
        self,
        args: "list[ArgumentPattern | OptionalPattern | ChoicePattern | DescPattern]",
        priority: int = 1,
    ):
        self.args_ = args
        self.priority = priority

    @property
    def args(self):
        """获取参数列表。"""
        return self.args_

    def __str__(self):
        return f"Template({self.args})"

    def __repr__(self):
        return self.__str__()


class OptionalPattern:
    """
    可选模式类，表示可选的命令参数或选项。

    :param flag: 可选标志，如 "option" 或 "o"
    :param args: 该选项下的模板列表（支持多个可选变体）
    """

    def __init__(self, flag: str | None, args: list[Template]):
        self.flag = flag
        self.args = args

    def __str__(self):
        return f'OptionalPattern("{self.flag}", {self.args})'

    def __repr__(self):
        return self.__str__()


class ChoicePattern:
    """选项模式类，表示一组互斥的字面量选项。

    :param options: 可选的字面量选项列表。
    :param optional: 是否允许整体省略。
    """

    def __init__(self, options: list[str], optional: bool = False):
        self.options = options
        self.optional = optional

    def __str__(self):
        return f"ChoicePattern({self.options}, optional={self.optional})"

    def __repr__(self):
        return self.__str__()


class Argument:
    def __init__(self, value: str):
        self.value = value


class Optional:
    """
    可选项类，表示解析后的可选参数。

    :param args: 可选项的参数字典
    :param flagged: 是否已被设置（有值）
    """

    def __init__(self, args: dict[str, dict], flagged=False):
        self.flagged = flagged
        self.args = args


class MatchedResult:
    def __init__(self, args: dict, original_template, priority: int = 1, choices: list[str] | None = None):
        self.args = args
        self.original_template = original_template
        self.priority = priority
        self.choices = choices or []

    def __str__(self):
        return f"MatchedResult({self.args}, {self.priority})"

    def __repr__(self):
        return self.__str__()


def _parse_choice_options(content: str, source: str) -> list[str]:
    options = [option.strip() for option in content.split("|")]
    if any(not option for option in options):
        raise InvalidTemplatePattern(f"Empty choice alternative: {source}")
    for option in options:
        if any(char.isspace() for char in option) or any(char in option for char in "<>[]{}()|"):
            raise InvalidTemplatePattern(f"Choice alternative must be a single literal token: {source}")
    if len({option.casefold() for option in options}) != len(options):
        raise InvalidTemplatePattern(f"Duplicate choice alternative: {source}")
    return options


def parse_template(argv: list[str], depth: int = 0) -> list[Template]:
    """将命令模板字符串解析为 Template 对象列表，支持递归处理嵌套的可选参数。

    模板语法：
        - `<arg>`：必需参数，使用 `< >` 包裹。
        - `(a|b)`：必选其一的字面量选项组，使用 `( )` 包裹。
        - `[a|b]`：可选字面量选项组，允许整体省略。
        - `[option]`：可选参数，使用 `[ ]` 包裹。
        - `[flag <arg>]`：带标志的可选参数。
        - `{description}`：描述信息，用于生成帮助文本。

    示例：
    ```
        > parse_template(["<source> [-o <destination>] {Copy a file}"])
        [Template([ArgumentPattern('source'),
        OptionalPattern('-o', [Template([ArgumentPattern('destination')])]),
         DescPattern('Copy a file')])]
    ```

    :param argv: 包含模板字符串的列表。
    :param depth: 当前递归深度，最大深度由 MAX_NEST_DEPTH 约束。
    :return: 解析后的 Template 对象列表。
    :raises InvalidTemplatePattern: 如果模板格式无效。
    """
    if depth > MAX_NEST_DEPTH:
        raise InvalidTemplatePattern("Template nesting too deep")

    templates = []
    argv_ = [a.strip() for a in argv if isinstance(a, str) and a.strip()]

    try:
        for a in argv_:
            if any(x in a for x in ["<[", ">{", "{<", "[{", "{["]):
                raise InvalidTemplatePattern(f"Illegal mixed bracket nesting: {a}")

            template = Template([])

            # 按正则将模板拆分为选项组、可选参数块、参数块与描述块，并以空格分隔。
            patterns = list(filter(None, re.split(r"(\(.*?\))|(\[.*?])|(<.*?>)|(\{.*})| ", a)))

            arg_names: set[str] = set()

            # 跟踪最后一次处理的模式类型（用于检查顺序合法性）。
            # 可选值包括 "argument"、"optional"、"optional_no_flag"、"desc" 与 "variadic"。
            last_type = None

            seen_desc = False

            seen_variadic = False

            for p in patterns:
                strip_pattern = p.strip()
                if not strip_pattern:
                    continue

                if strip_pattern.startswith("["):
                    if not strip_pattern.endswith("]"):
                        raise InvalidTemplatePattern(f"Broken optional block: {p}")

                    inner = strip_pattern[1:-1].strip()
                    if not inner:
                        raise InvalidTemplatePattern("Empty optional block [] not allowed")

                    if "|" in inner and not inner.startswith(("-", "<")):
                        if last_type == "desc":
                            raise InvalidTemplatePattern(f"Optional cannot follow description: {p}")
                        if last_type == "optional_no_flag":
                            raise InvalidTemplatePattern(f"Two no-flag optional arguments not allowed: {p}")

                        options = _parse_choice_options(inner, p)
                        for option in options:
                            if option in arg_names:
                                raise InvalidTemplatePattern(f'Duplicate argument: "{option}"')
                            arg_names.add(option)
                        template.args.append(ChoicePattern(options, optional=True))
                        last_type = "optional_no_flag"
                        continue

                    optional_patterns = inner.split(" ")
                    flag = None
                    args = []

                    if optional_patterns[0].startswith("<"):
                        if not optional_patterns[0].endswith(">"):
                            raise InvalidTemplatePattern(f"Broken argument block: {p}")
                        if not optional_patterns[0][1:-1].strip():
                            raise InvalidTemplatePattern("Empty argument block <> not allowed")
                        args += optional_patterns
                    else:
                        flag = optional_patterns[0]
                        args += optional_patterns[1:]

                    if flag and flag.startswith("-") and not flag.startswith("--") and len(flag) != 2:
                        raise InvalidTemplatePattern(f"Short option must contain exactly one character: {flag}")

                    if flag and flag.startswith("{"):
                        raise InvalidTemplatePattern(f"Optional flag cannot be description: {flag}")

                    arg_names_ = set()
                    for arg in args:
                        if arg in arg_names_:
                            raise InvalidTemplatePattern(f'Duplicate argument in optional flag "{flag}": {arg}')
                        arg_names_.add(arg)

                    if not flag:
                        for arg in args:
                            if arg in arg_names:
                                raise InvalidTemplatePattern(f"Duplicate required argument: {arg}")
                            arg_names.add(arg)

                    if last_type == "desc":
                        raise InvalidTemplatePattern(f"Optional argument cannot follow description: {p}")
                    if last_type == "optional_no_flag" and not flag:
                        raise InvalidTemplatePattern(f"Two no-flag optional arguments not allowed: {p}")

                    template.args.append(
                        OptionalPattern(flag=flag, args=parse_template([" ".join(args)], depth + 1) if args else [])
                    )
                    last_type = "optional" if flag else "optional_no_flag"

                elif strip_pattern.startswith("("):
                    if not strip_pattern.endswith(")"):
                        raise InvalidTemplatePattern(f"Broken choice block: {p}")

                    if last_type == "desc":
                        raise InvalidTemplatePattern(f"Choice cannot follow description: {p}")

                    options = _parse_choice_options(strip_pattern[1:-1].strip(), p)
                    for option in options:
                        if option in arg_names:
                            raise InvalidTemplatePattern(f'Duplicate argument: "{option}"')
                        arg_names.add(option)
                    template.args.append(ChoicePattern(options))
                    last_type = "argument"

                elif strip_pattern.startswith("{"):
                    if not strip_pattern.endswith("}"):
                        raise InvalidTemplatePattern(f"Broken description block: {p}")

                    if seen_desc:
                        raise InvalidTemplatePattern(f"Multiple descriptions not allowed: {p}")
                    seen_desc = True

                    desc = strip_pattern[1:-1].strip()
                    if not desc:
                        raise InvalidTemplatePattern("Empty description block {} not allowed")

                    template.args.append(DescPattern(desc))
                    last_type = "desc"

                else:
                    if strip_pattern.startswith("(") or strip_pattern.endswith(")"):
                        raise InvalidTemplatePattern(f"Broken choice block: {p}")
                    if "|" in strip_pattern:
                        raise InvalidTemplatePattern(f"Choice alternatives must be wrapped in () or []: {p}")

                    if strip_pattern.startswith("<"):
                        if not strip_pattern.endswith(">"):
                            raise InvalidTemplatePattern(f"Broken argument block: {p}")
                        if not strip_pattern[1:-1].strip():
                            raise InvalidTemplatePattern("Empty argument block <> not allowed")

                    if last_type in ("optional", "optional_no_flag"):
                        raise InvalidTemplatePattern(f"Argument cannot follow optional block: {p}")
                    if last_type == "desc":
                        raise InvalidTemplatePattern(f"Argument cannot follow description: {p}")

                    if strip_pattern in arg_names:
                        raise InvalidTemplatePattern(f'Duplicate argument: "{strip_pattern}"')

                    # ... 表示可以接收任意多个参数。
                    if strip_pattern == "...":
                        if seen_variadic:
                            raise InvalidTemplatePattern('Duplicate "..." not allowed')
                        seen_variadic = True
                        last_type = "variadic"
                        template.args.append(ArgumentPattern("..."))
                        continue

                    arg_names.add(strip_pattern)
                    template.args.append(ArgumentPattern(strip_pattern))
                    last_type = "argument"

            templates.append(template)

        return templates

    except InvalidTemplatePattern as e:
        traceback.print_exc()
        raise e


def templates_to_str(templates: list[Template], with_desc=False, simplify=True) -> list[str]:
    """将 Template 对象列表转换为可读的帮助文本字符串。

    示例：
    ```
        > template = Template([ArgumentPattern('<source>'), OptionalPattern('-o', [Template([ArgumentPattern('<destination>')])]), DescPattern('Copy a file')])
        > templates_to_str([template])
        ['<source> [-o <destination>] - Copy a file']
    ```

    :param templates: Template 对象列表。
    :param with_desc: 是否包含描述信息，用于生成详细帮助。
    :param simplify: 是否去除相邻重复的描述。
    :return: 字符串列表，每个字符串代表一个模板的可读形式。
    """
    text = []
    last_desc = None

    for template in templates:
        arg_text = []
        sub_arg_text = []
        has_desc = False

        for arg in template.args:
            if isinstance(arg, ArgumentPattern):
                sub_arg_text.append(arg.name)
            elif isinstance(arg, ChoicePattern):
                body = "|".join(arg.options)
                sub_arg_text.append(f"[{body}]" if arg.optional else f"({body})")
            elif isinstance(arg, OptionalPattern):
                t = "["
                if arg.flag:
                    t += arg.flag
                if arg.args:
                    if arg.flag:
                        t += " "
                    t += " ".join(templates_to_str(arg.args, simplify=False))
                t += "]"
                sub_arg_text.append(t)
            elif isinstance(arg, DescPattern):
                has_desc = True
                sub_arg_text_ = " ".join(sub_arg_text)
                sub_arg_text.clear()

                if simplify and last_desc == arg.text:
                    continue

                if with_desc:
                    if sub_arg_text_:
                        arg_text.append(sub_arg_text_ + " - " + arg.text)
                    else:
                        arg_text.append("- " + arg.text)

                last_desc = arg.text

        if not has_desc:
            arg_text.append(" ".join(sub_arg_text))
            sub_arg_text.clear()

        if arg_text:
            text.append(" ".join(arg_text))

    return text


# POSIX 选项终止符，其后的 token 均作为操作数解析。
OPTION_TERMINATOR = "--"


def _split_option_terminator(argv: Sequence[str]) -> tuple[list[str], list[str]]:
    # 按 POSIX 约定（Utility Syntax Guideline 10），首个 `--` 之后的 token 均作为操作数处理，
    # 因此选项匹配仅在 `--` 之前执行，`--` 本身不进入参数值。
    if OPTION_TERMINATOR in argv:
        index = argv.index(OPTION_TERMINATOR)
        return list(argv[:index]), list(argv[index + 1 :])
    return list(argv), []


def _find_option(argv: list[str], flag: str, allow_inline: bool = True) -> tuple[int, str | None] | None:
    # 内联值 `--flag=value` 仅当 `allow_inline` 为 True 且标志以 `-` 开头时启用，按第一个 `=`
    # 切分，允许值为空字符串或自身包含 `=`。非 `-` 开头的标志（如子命令名称）仅执行精确匹配。
    if not flag:
        return None

    allow_inline = allow_inline and flag.startswith("-")
    inline_prefix = flag + "="
    for index, token in enumerate(argv):
        if token == flag:
            return index, None
        if allow_inline and token.startswith(inline_prefix):
            return index, token[len(inline_prefix) :]

    return None


def _join_tokens(tokens: list[str], leading_gap: bool = False) -> str:
    # 非 CommandToken 的调用方（如测试直接传入的字符串）没有 gap 属性，按单个空格处理。
    if not tokens:
        return ""
    parts = [getattr(tokens[0], "gap", " ") or " "] if leading_gap else []
    parts.append(str(tokens[0]))
    for token in tokens[1:]:
        parts.append(getattr(token, "gap", " "))
        parts.append(str(token))
    return "".join(parts)


def parse_argv(argv: Sequence[str], templates: list["Template"]) -> MatchedResult:
    """根据给定的模板列表解析命令行参数。

    采用贪心匹配算法逐个尝试模板，筛选出所有必需参数均满足的结果，再按优先级选择最佳匹配。

    优先级计算规则：
    - 基础优先级来自 Template 的 priority 值。
    - 每个成功匹配的布尔标志额外增加 1 分。
    - 存在多个相同优先级时，再按具备取值的参数数量排序。

    参数类型说明：
    - `<param>`：值参数，必须接收一个参数值，例如 `<file>`、`<name>`。
    - `flag`：标志参数，判断是否存在于参数列表中（True 或 False），例如 `-v`。
    - `...`：可变长参数，可接收 0 个或多个参数。
    - `[flag <param>]`：可选参数，可携带标志与子参数。

    POSIX 兼容行为：
    - ``--``：选项终止符，其后的 token 均按操作数处理，``--`` 本身丢弃。
    - ``--flag=value`` / ``-p=value``：带子参数的选项支持内联值，等价于 ``--flag value``，
      按第一个 ``=`` 切分，允许值为空或自身包含 ``=``。无子参数的布尔标志不接受该形式。
    - 选项可出现在操作数之间的任意位置（GNU 风格排列），仅首个 ``--`` 具有特殊含义。

    示例：
    - 模板：Template([ArgumentPattern('<lang>'), OptionalPattern('-v', [...])])
    - 输入：argv = ["python", "-v"]
    - 输出：MatchedResult({"<lang>": "python", "-v": True}, template, priority)

    :param argv: 命令行参数列表（不包含命令名称本身）。
    :param templates: 可用的模板列表，逐个尝试匹配。
    :return: 包含 `args`、`original_template` 与 `priority` 的 MatchedResult 对象。
    :raises InvalidCommandFormatError: 无法与任何模板匹配时抛出。
    """
    matched_result = []

    for template in templates:
        try:
            # 选项匹配仅在 `--` 之前执行，切片返回新列表以保护调用方传入的 argv。
            argv_copy, operand_argv = _split_option_terminator(argv)
            parsed_argv = {}
            original_template = template
            afters = []
            missed = False
            choices = []

            args = [x for x in template.args if not isinstance(x, DescPattern)]
            if not args:
                continue

            for a in args:
                if isinstance(a, OptionalPattern):
                    if not a.flag:
                        afters.append(a.args[0])
                        continue

                    parsed_argv[a.flag] = Optional({}, flagged=False)

                    has_sub_args = bool(a.args)
                    found = _find_option(argv_copy, a.flag, allow_inline=has_sub_args)
                    if found is not None:
                        index_flag, inline_value = found
                        if not has_sub_args:
                            parsed_argv[a.flag] = Optional({}, flagged=True)
                            del argv_copy[index_flag]
                        else:
                            len_t_args = len(a.args[0].args)
                            sub_argv = [] if inline_value is None else [inline_value]
                            needed = len_t_args - len(sub_argv)
                            consumed = 0
                            if needed > 0:
                                following = argv_copy[index_flag + 1 :]
                                consumed = min(needed, len(following))
                                sub_argv.extend(following[:consumed])

                            if sub_argv:
                                parsed_argv[a.flag] = Optional(parse_argv(sub_argv, a.args).args, flagged=True)
                                del argv_copy[index_flag : index_flag + 1 + consumed]

            argv_copy = argv_copy + operand_argv

            for a in args:
                if isinstance(a, ChoicePattern):
                    token = str(argv_copy[0]).casefold() if argv_copy else None
                    chosen = next((option for option in a.options if option.casefold() == token), None)
                    if chosen is not None:
                        parsed_argv[chosen] = True
                        choices.append(chosen)
                        del argv_copy[0]
                    elif not a.optional:
                        missed = True
                        break
                    continue

                if isinstance(a, ArgumentPattern):
                    if a.name.startswith("<"):
                        if len(argv_copy) > 0:
                            parsed_argv[a.name] = Argument(str(argv_copy[0]))
                            del argv_copy[0]
                        else:
                            parsed_argv[a.name] = False

                    elif a.name == "...":
                        # 可变长参数延迟至 afters 中统一接收剩余参数。
                        afters.append(Template([a]))

                    else:
                        # 标志参数仅接受精确匹配，`flag=value` 形式不视为该标志。
                        found = _find_option(argv_copy, a.name, allow_inline=False)
                        parsed_argv[a.name] = found is not None
                        if found is not None:
                            del argv_copy[found[0]]

            if missed:
                continue

            if argv_copy:
                if afters:
                    ai = 1
                    for arg in afters:
                        subi = 1
                        for sub_args in arg.args:
                            if isinstance(sub_args, ArgumentPattern):
                                if sub_args.name.startswith("<"):
                                    if len(argv_copy) > 0:
                                        if len(afters) == ai and len(arg.args) == subi:
                                            # 末尾值参数接收全部剩余参数并保留原始空白。
                                            parsed_argv[sub_args.name] = Argument(_join_tokens(argv_copy))
                                            argv_copy.clear()
                                        else:
                                            parsed_argv[sub_args.name] = Argument(str(argv_copy[0]))
                                            del argv_copy[0]
                                    else:
                                        parsed_argv[sub_args.name] = False

                                elif sub_args.name == "...":
                                    parsed_argv[sub_args.name] = [Argument(str(x)) for x in argv_copy]
                                    del argv_copy[:]

                                else:
                                    found = _find_option(argv_copy, sub_args.name, allow_inline=False)
                                    parsed_argv[sub_args.name] = found is not None
                                    if found is not None:
                                        del argv_copy[found[0]]
                            subi += 1
                        ai += 1

                # 剩余参数按原始空白追加至最后一个值参数中并清空缓冲，避免重复处理。
                if argv_copy:
                    template_arguments = [arg for arg in args if isinstance(arg, ArgumentPattern)]
                    if template_arguments:
                        if isinstance(template_arguments[-1], ArgumentPattern):
                            if template_arguments[-1].name.startswith("<"):
                                argv_keys = list(parsed_argv.keys())
                                last_value = cast(
                                    Argument, parsed_argv[argv_keys[argv_keys.index(template_arguments[-1].name)]]
                                )
                                last_value.value += _join_tokens(argv_copy, leading_gap=True)
                                argv_copy.clear()

            matched_result.append(MatchedResult(parsed_argv, original_template, template.priority, choices))
        except TypeError:
            traceback.print_exc()
            continue

    filtered_result = []
    for m in matched_result:
        filtered = False
        args_ = m.args
        for keys in args_:
            if isinstance(args_[keys], Optional):
                if not args_[keys].flagged:
                    args_[keys] = False
                else:
                    if not args_[keys].args:
                        args_[keys] = True
                    else:
                        args_[keys] = args_[keys].args

            elif isinstance(args_[keys], Argument):
                args_[keys] = args_[keys].value

            elif isinstance(args_[keys], list):
                args_[keys] = [v.value for v in args_[keys] if isinstance(v, Argument)]

            elif isinstance(args_[keys], bool):
                if not args_[keys]:
                    filtered = True
                    break

        if not filtered:
            filtered_result.append(m)

    len_filtered_result = len(filtered_result)

    if len_filtered_result > 1:
        priority_result = {}

        for f in filtered_result:
            priority = f.priority
            for keys in f.args:
                if f.args[keys] is True:
                    priority += 1

            if priority not in priority_result:
                priority_result[priority] = [f]
            else:
                priority_result[priority].append(f)

        max_ = max(priority_result.keys())

        if len(priority_result[max_]) > 1:
            new_priority_result = {}
            for p in priority_result[max_]:
                new_priority = p.priority
                for keys in p.args:
                    if p.args[keys]:
                        new_priority += 1

                if new_priority not in new_priority_result:
                    new_priority_result[new_priority] = [p]
                else:
                    new_priority_result[new_priority].append(p)

            max_ = max(new_priority_result.keys())
            return new_priority_result[max_][0]

        return priority_result[max_][0]

    if len_filtered_result == 0:
        raise InvalidCommandFormatError

    return filtered_result[0]
