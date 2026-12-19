"""脚手架。

``akaribot new module <name>`` 根据交互选项生成模块包，包含包元数据、包清单、源码、locale，以及可选的配置、
数据库、测试与发布工作流文件。

交互问答中的每一项均对应一个命令行选项，指定 ``--non-interactive`` 时仅使用命令行选项与默认值，跳过全部交互提问。

``akaribot new adapter <name>`` 使用同一套交互问答与渲染机制生成平台适配器包。生成的包包含 info、features、
context、bot 4 个基础文件及可选的配置模板，结构与 ``packages/adapters/`` 下既有适配器一致。

模板来自仓库内的 ``templates/module/`` 与 ``templates/adapter/``，渲染规则参见 ``templates/README.md``，
路径与正文中的 ``[@name@]`` 占位符在 Jinja2 渲染之后替换。
"""

from __future__ import annotations

import html
import json
import keyword
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import typer
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from akaribot.cli import i18n, invocation

app = typer.Typer(help=i18n.t("cli.new.help"))

# 模板目录依次按命令行参数、环境变量、当前目录向上的 templates/module、CLI 源码目录定位。
TEMPLATE_DIR_ENV = "AKARIBOT_TEMPLATE_DIR"
TEMPLATE_RELATIVE = ("templates", "module")
TEMPLATE_MARKER = "pyproject.toml.j2"

PLACEHOLDER_PATTERN = re.compile(r"\[@([a-z_]+)@\]")
MODULE_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
COMMAND_SEPARATOR = "::"
COMPONENT_CHOICES = ("command", "regex", "schedule", "hook", "event")
GIT_AUTHOR_FALLBACK = "AkariBot"
DEFAULT_LICENSE = "AGPL-3.0"
DEFAULT_MESSAGE = "Hello World!"
MODULE_ADD_TIMEOUT = 120.0
# 脚手架生成的 locales/zh_cn.json 与示例文档固定使用简体中文文案。
SCAFFOLD_LOCALE = "zh_cn"


def _scaffold_t(key: str, **kwargs: object) -> str:
    return i18n.locale(SCAFFOLD_LOCALE).t(key, **kwargs)


# 由交互选项控制的模板文件，未启用时跳过渲染及对应目录创建。
OPTIONAL_TEMPLATES: dict[str, str] = {
    "akaribot/modules/[@module_name@]/config.py.j2": "has_config",
    "akaribot/modules/[@module_name@]/database/__init__.py.j2": "has_database",
    "akaribot/modules/[@module_name@]/database/models.py.j2": "has_database",
    "akaribot/modules/[@module_name@]/migrations/__init__.py.j2": "has_database",
    "akaribot/modules/[@module_name@]/migrations/0001_initial.py.j2": "has_database",
    "akaribot/modules/[@module_name@]/assets/.gitkeep": "has_assets",
    "tests/test_[@module_name@].py.j2": "with_tests",
}

# 公开接口导入的书写顺序，按实际使用的组件裁剪，避免生成未使用的导入语句。
API_IMPORT_ORDER = ("Bot", "EventInfo", "HookPoint", "I18NContext", "IntervalTrigger", "module")

# 适配器模板的定位顺序与模块一致，但相对目录与 README 中的取值含义不同。
ADAPTER_TEMPLATE_RELATIVE = ("templates", "adapter")
ADAPTER_TEMPLATE_MARKER = "pyproject.toml.j2"
# 模板维护说明与自检脚本仅保留在源码仓库内。
ADAPTER_TEMPLATE_SKIP = frozenset({"TEMPLATE.md", "selfcheck.py"})

# 由交互选项控制的适配器模板文件，未启用时跳过渲染。
ADAPTER_OPTIONAL_TEMPLATES: dict[str, str] = {
    "akaribot/adapters/[@module_name@]/config.py.j2": "has_config",
}

PLATFORM_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,47}$")
FEATURE_PATTERN = re.compile(r"^([a-z][a-z0-9_]*)(?:=(true|false))?$")
FIELD_PATTERN = re.compile(r"^([a-z][a-z0-9_]*)(?::([a-z]+))?(?:=(.*))?$", re.DOTALL)
FIELD_TYPES = ("str", "bool", "int", "float", "list")
# 默认能力集是聊天平台的常见能力。未实现的由作者在 features.py 中重置为 False。
ADAPTER_DEFAULT_FEATURES = ("support_image", "support_mention", "support_quote", "support_delete")
CREDENTIAL_DEFAULT_SUFFIX = "_token"
TRUTHY_VALUES = ("true", "1", "yes")

FLAG_WITH_ARG_PATTERN = re.compile(r"\[-{1,2}([A-Za-z][A-Za-z0-9_-]*)\s+<([A-Za-z_][A-Za-z0-9_]*)>\]")
OPTIONAL_ARG_PATTERN = re.compile(r"\[\s*<([A-Za-z_][A-Za-z0-9_]*)>\s*\]")
REQUIRED_ARG_PATTERN = re.compile(r"<([A-Za-z_][A-Za-z0-9_]*)>")
FLAG_PATTERN = re.compile(r"\[-{0,2}([A-Za-z_][A-Za-z0-9_]*)\]")


@dataclass(frozen=True)
class CommandEntry:
    """一条命令的模板与文案。

    :param template: 命令模板，空字符串表示模块的默认命令。
    :param help_text: 写入 locale 的帮助文本。
    :param message_text: 回复文案，同时作为生成测试的期望值。
    """

    template: str
    help_text: str = ""
    message_text: str = ""

    @property
    def token(self) -> str:
        """命令在 locale 键与测试名称中使用的简称，来自模板的首个字面量词。"""
        for word in self.template.split():
            if word.startswith(("-", "<", "[")):
                continue
            cleaned = re.sub(r"[^a-z0-9_]", "", word.lower())
            if cleaned:
                return cleaned
        return "default"


@dataclass(frozen=True)
class CommandParam:
    """命令模板元素对应的函数参数。

    :param name: 参数名，连字符统一转换为下划线。
    :param annotation: 类型标注。
    :param default: 默认值字面量。
    """

    name: str
    annotation: str
    default: str


@dataclass
class ModulePlan:
    """一次模块生成的交互选项配置。

    :param name: 模块名称，同时用作包名、entry point 名称、locale 键前缀与表名前缀。
    :param desc: 模块简短说明。
    :param author: 作者名称。
    :param license: 许可证标识。
    :param aliases: 命令别名。
    :param available_for: 支持平台，空列表表示全部平台。
    :param exclude_from: 排除平台。
    :param components: 启用的组件列表。
    :param commands: 命令列表，仅在启用 command 组件时非空。
    :param has_config: 是否生成配置文件。
    :param has_database: 是否生成数据库文件与迁移。
    :param has_assets: 是否生成包内只读资源目录。
    :param has_data_dir: 是否生成运行时数据目录示例。
    :param with_tests: 是否生成测试。
    """

    name: str
    desc: str
    author: str
    license: str
    aliases: list[str] = field(default_factory=list)
    available_for: list[str] = field(default_factory=list)
    exclude_from: list[str] = field(default_factory=list)
    components: list[str] = field(default_factory=list)
    commands: list[CommandEntry] = field(default_factory=list)
    has_config: bool = False
    has_database: bool = False
    has_assets: bool = False
    has_data_dir: bool = False
    with_tests: bool = False


@dataclass(frozen=True)
class ConfigField:
    """一条平台配置字段声明。

    :param name: 字段名称，同时用作配置表的键与 locale 配置注释的键名后缀。
    :param annotation: 类型标注，取值来自 ``FIELD_TYPES``。
    :param default: 默认值字面量，直接写入 ``config.py``。
    """

    name: str
    annotation: str
    default: str


@dataclass
class AdapterPlan:
    """一次适配器生成的交互选项配置。

    :param name: 适配器名称，同时用作目录名、entry point 名称、配置表后缀与 locale 键前缀。
    :param platform_name: 平台显示名称，写入 ``info.py`` 并通过 ``Info.resolve_client_name()`` 生成前缀。
    :param desc: 适配器简短说明。
    :param author: 作者名称。
    :param license: 许可证标识。
    :param features: 平台能力开关，按录入顺序排列。
    :param has_config: 是否生成 ``config.py`` 与 manifest 的配置表声明。
    :param config_fields: 非机密的配置字段。
    :param credential_fields: 登录信息字段，写入 ``secret`` 表与 manifest 的 ``credential_fields``。
    """

    name: str
    platform_name: str
    desc: str
    author: str
    license: str
    features: list[tuple[str, bool]] = field(default_factory=list)
    has_config: bool = False
    config_fields: list[ConfigField] = field(default_factory=list)
    credential_fields: list[ConfigField] = field(default_factory=list)


def snake_case(name: str) -> str:
    """将模板元素名称规范化为有效的参数名。

    :param name: 模板中的元素名称。
    :return: 连字符替换为下划线后的名称。
    """
    return name.replace("-", "_")


def camel_case(name: str) -> str:
    """将模块名称转换为大驼峰格式，用作数据库模型类名。

    :param name: 模块名称，形如 ``twenty_four``。
    :return: 大驼峰格式，形如 ``TwentyFour``。
    """
    return "".join(part.capitalize() for part in name.split("_") if part)


def python_literal(value: str) -> str:
    """将字符串格式化为双引号 Python 字面量。

    :param value: 原始文本。
    :return: 可直接嵌入源码的字面量。
    """
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def command_params(template: str) -> list[CommandParam]:
    """由命令模板推导函数参数。

    4 条规则与 parser 的解析约定一致，其中 ``<arg>`` 与 ``[<arg>]`` 是取值参数，``[flag]`` 与
    ``[-f]`` 是布尔开关，``[--foo <bar>]`` 使用其子参数名。包含冒号等无法作为参数名的元素
    会被跳过，需要时由作者自行使用 ``Param`` 标注。

    :param template: 命令模板。
    :return: 按模板出现顺序排列的参数。
    """
    remaining = template
    found: list[tuple[int, CommandParam]] = []
    for pattern in (FLAG_WITH_ARG_PATTERN, OPTIONAL_ARG_PATTERN, REQUIRED_ARG_PATTERN):
        for match in pattern.finditer(remaining):
            name = match.group(2) if pattern is FLAG_WITH_ARG_PATTERN else match.group(1)
            found.append((match.start(), CommandParam(snake_case(name), "str | None", "None")))
        remaining = pattern.sub(" ", remaining)
    for match in FLAG_PATTERN.finditer(remaining):
        found.append((match.start(), CommandParam(snake_case(match.group(1)), "bool", "False")))
    return [param for _, param in sorted(found, key=lambda item: item[0])]


def command_example(template: str) -> str:
    """提取命令模板中的字面量部分，作为集成测试的输入。

    :param template: 命令模板。
    :return: 移除 ``<arg>`` 与 ``[opt]`` 元素并规整空白后的文本。
    """
    stripped = template
    for pattern in (FLAG_WITH_ARG_PATTERN, OPTIONAL_ARG_PATTERN, FLAG_PATTERN, REQUIRED_ARG_PATTERN):
        stripped = pattern.sub(" ", stripped)
    stripped = re.sub(r"\[[^\]]*\]", " ", stripped)
    return " ".join(stripped.split())


def fill_placeholders(text: str, values: dict[str, str]) -> str:
    """还原 HTML 实体并替换占位符，与 ``.agents/scripts/render_templates.py`` 使用同一套规则。

    :param text: 模板路径或渲染后的文本。
    :param values: 占位符取值。
    :return: 还原并替换后的文本。
    """
    return PLACEHOLDER_PATTERN.sub(lambda match: values.get(match.group(1), match.group(0)), html.unescape(text))


def placeholder_values(plan: ModulePlan) -> dict[str, str]:
    """生成占位符取值映射，键名与模板 README 的表格一致。

    :param plan: 模块生成参数。
    :return: 占位符到取值的映射。
    """
    return {
        "module_name": plan.name,
        "module_class": camel_case(plan.name),
        "module_desc": plan.desc,
        "author": plan.author,
        "license": plan.license,
    }


def template_root(
    override: Path | None = None,
    relative: tuple[str, ...] = TEMPLATE_RELATIVE,
    marker: str = TEMPLATE_MARKER,
    missing_message: str | None = None,
) -> Path:
    """定位模板目录。

    查找顺序依次为命令行参数、``AKARIBOT_TEMPLATE_DIR``、当前目录逐级向上的相对目录以及 CLI 源码目录逐级
    向上。前 2 项用于打包后运行与本机调试，后 2 项用于克隆的源码仓库环境。

    :param override: 命令行指定的模板目录，未指定时为 ``None``。
    :param relative: 相对仓库根目录的模板目录，模块与适配器各有一套。
    :param marker: 用于判定候选目录是否为目标模板目录的文件名。
    :param missing_message: 全部候选位置均不存在时的错误文本。
    :return: 模板目录的绝对路径。
    :raises typer.BadParameter: 全部候选位置均未找到模板目录。
    """
    candidates: list[Path] = []
    if override is not None:
        candidates.append(override)
    if configured := os.environ.get(TEMPLATE_DIR_ENV):
        candidates.append(Path(configured))
    for base in (Path.cwd(), *Path.cwd().parents):
        candidates.append(base.joinpath(*relative))
    for base in Path(__file__).resolve().parents[:8]:
        candidates.append(base.joinpath(*relative))
    for candidate in candidates:
        if (candidate / marker).is_file():
            return candidate.resolve()
    if missing_message is not None:
        raise typer.BadParameter(missing_message)
    raise typer.BadParameter(i18n.t("cli.new.module.template_missing", marker=marker, env=TEMPLATE_DIR_ENV))


def split_entries(answer: str) -> list[str]:
    """切分逗号分隔的输入文本，去除首尾空白并去重，同时保持输入顺序。

    :param answer: 原始输入文本，支持中英文逗号分隔。
    :return: 条目列表。
    """
    entries: list[str] = []
    for item in re.split(r"[,，]", answer):
        cleaned = item.strip()
        if cleaned and cleaned not in entries:
            entries.append(cleaned)
    return entries


def split_platforms(answer: str) -> tuple[list[str], list[str]]:
    """将平台输入文本拆分为支持与排除 2 组。

    ``*`` 表示全部平台，等价于不限制。以 ``-`` 开头的条目进入排除组，例如 ``-web``。

    :param answer: 原始输入文本。
    :return: 二元组，依次为 ``available_for`` 与 ``exclude_from``。
    """
    available: list[str] = []
    excluded: list[str] = []
    for entry in split_entries(answer):
        if entry == "*":
            available.clear()
        elif entry.startswith("-"):
            excluded.append(entry[1:])
        else:
            available.append(entry)
    return available, excluded


def parse_command_option(value: str) -> CommandEntry:
    """解析单个 ``--command`` 取值。

    格式为 ``模板`` 或 ``模板 :: 说明``，模板为空表示模块的默认命令。

    :param value: 命令行取值。
    :return: 命令条目。
    """
    template, separator, help_text = value.partition(COMMAND_SEPARATOR)
    return CommandEntry(template=template.strip(), help_text=help_text.strip() if separator else "")


def validate_module_name(name: str) -> None:
    """校验模块名称是否可用作包名、entry point 名称与 TOML 键名。

    :param name: 模块名称。
    :raises typer.BadParameter: 名称不符合规范。
    """
    if not MODULE_NAME_PATTERN.match(name):
        raise typer.BadParameter(i18n.t("cli.new.module.invalid_name"))
    if keyword.iskeyword(name):
        raise typer.BadParameter(i18n.t("cli.new.module.keyword_name", name=name))


def validate_components(components: list[str]) -> list[str]:
    """校验并去重已选组件列表。

    :param components: 原始组件列表。
    :return: 去重后的组件列表。
    :raises typer.BadParameter: 出现未知组件名称。
    """
    unknown = [item for item in components if item not in COMPONENT_CHOICES]
    if unknown:
        raise typer.BadParameter(
            i18n.t(
                "cli.new.module.unknown_components",
                unknown=", ".join(unknown),
                choices=", ".join(COMPONENT_CHOICES),
            )
        )
    return list(dict.fromkeys(components))


def prompt_text(value: str | None, question: str, default: str, non_interactive: bool) -> str:
    """获取文本答案，优先使用选项值，交互模式发起提问，非交互模式使用默认值。

    :param value: 命令行指定的取值。
    :param question: 交互提问文本。
    :param default: 默认值。
    :param non_interactive: 是否为非交互模式。
    :return: 最终取值。
    """
    if value is not None:
        return value
    if non_interactive:
        return default
    return typer.prompt(question, default=default)


def prompt_flag(value: bool | None, question: str, default: bool, non_interactive: bool) -> bool:
    """获取布尔选项值，取值优先级与 :func:`prompt_text` 相同。

    :param value: 命令行指定的取值。
    :param question: 交互提问文本。
    :param default: 默认值。
    :param non_interactive: 是否为非交互模式。
    :return: 最终取值。
    """
    if value is not None:
        return value
    if non_interactive:
        return default
    return typer.confirm(question, default=default)


def prompt_list(values: list[str], question: str, default: list[str], non_interactive: bool) -> list[str]:
    """获取可多次指定选项的取值列表，取值优先级与 :func:`prompt_text` 相同。

    :param values: 命令行指定的取值。
    :param question: 交互提问文本。
    :param default: 默认值。
    :param non_interactive: 是否为非交互模式。
    :return: 最终取值。
    """
    if values:
        return list(values)
    if non_interactive:
        return list(default)
    return split_entries(typer.prompt(question, default=", ".join(default)))


def ask_commands(module_name: str) -> list[CommandEntry]:
    """交互式逐条录入命令，直至结束添加。

    :param module_name: 模块名称，用于生成默认说明。
    :return: 命令条目列表，可能为空。
    """
    entries: list[CommandEntry] = []
    while typer.confirm(i18n.t("cli.new.module.prompt_add_command"), default=not entries):
        template = typer.prompt(i18n.t("cli.new.module.prompt_command_template"), default="").strip()
        default_help = command_doc(module_name, template)
        help_text = typer.prompt(i18n.t("cli.new.module.prompt_command_help"), default=default_help).strip()
        entries.append(CommandEntry(template=template, help_text=help_text))
    return entries


def command_doc(module_name: str, template: str) -> str:
    """生成命令的默认说明文本。

    :param module_name: 模块名称。
    :param template: 命令模板，空字符串表示默认命令。
    :return: 帮助文本。
    """
    if not template:
        return _scaffold_t("cli.new.scaffold.default_command_doc", name=module_name)
    return _scaffold_t("cli.new.scaffold.subcommand_doc", module=module_name, subcommand=template.split()[0])


def build_commands(module_name: str, entries: list[CommandEntry]) -> list[CommandEntry]:
    """补充命令的默认说明与回复文案。

    :param module_name: 模块名称。
    :param entries: 录入的命令条目。
    :return: 补充后的命令条目。
    """
    built: list[CommandEntry] = []
    for entry in entries:
        token = entry.token
        help_text = entry.help_text or command_doc(module_name, entry.template)
        message_text = entry.message_text or (
            DEFAULT_MESSAGE if not entry.template else _scaffold_t("cli.new.scaffold.command_reply", token=token)
        )
        built.append(CommandEntry(entry.template, help_text, message_text))
    return built


def collect_plan(
    *,
    name: str | None,
    desc: str | None,
    author: str | None,
    license: str | None,
    aliases: list[str],
    platforms: list[str],
    excluded_platforms: list[str],
    components: list[str],
    commands: list[str],
    has_config: bool | None,
    has_database: bool | None,
    has_assets: bool | None,
    has_data_dir: bool | None,
    with_tests: bool | None,
    non_interactive: bool,
) -> ModulePlan:
    """按固定顺序收集模块生成参数，交互模式逐项提问，非交互模式使用命令行选项与默认值。

    :return: 模块生成参数。
    """
    if name is None:
        if non_interactive:
            raise typer.BadParameter(i18n.t("cli.new.module.name_required"))
        name = typer.prompt(i18n.t("cli.new.module.prompt_name"))
    validate_module_name(name)

    desc = prompt_text(
        desc,
        i18n.t("cli.new.module.prompt_desc"),
        i18n.t("cli.new.module.desc_default", name=name),
        non_interactive,
    )
    default_author = detect_author()
    author = prompt_text(author, i18n.t("cli.new.module.prompt_author"), default_author, non_interactive)
    license = prompt_text(license, i18n.t("cli.new.module.prompt_license"), DEFAULT_LICENSE, non_interactive)

    aliases = prompt_list(aliases, i18n.t("cli.new.module.prompt_aliases"), [], non_interactive)
    if not platforms and not excluded_platforms and not non_interactive:
        answer = typer.prompt(i18n.t("cli.new.module.prompt_platforms"), default="")
        platforms, excluded_platforms = split_platforms(answer)

    components = validate_components(
        prompt_list(
            components,
            i18n.t("cli.new.module.prompt_components", choices=", ".join(COMPONENT_CHOICES)),
            ["command"],
            non_interactive,
        )
    )

    entries = [parse_command_option(value) for value in commands] if "command" in components else []
    if "command" in components:
        if not entries and not non_interactive:
            entries = ask_commands(name)
        if not entries:
            entries = [CommandEntry(template="")]

    return ModulePlan(
        name=name,
        desc=desc,
        author=author,
        license=license,
        aliases=aliases,
        available_for=list(platforms),
        exclude_from=list(excluded_platforms),
        components=components,
        commands=build_commands(name, entries),
        has_config=prompt_flag(has_config, i18n.t("cli.new.module.prompt_config"), False, non_interactive),
        has_database=prompt_flag(has_database, i18n.t("cli.new.module.prompt_database"), False, non_interactive),
        has_assets=prompt_flag(has_assets, i18n.t("cli.new.module.prompt_assets"), False, non_interactive),
        has_data_dir=prompt_flag(has_data_dir, i18n.t("cli.new.module.prompt_data_dir"), False, non_interactive),
        with_tests=prompt_flag(with_tests, i18n.t("cli.new.module.prompt_tests"), True, non_interactive),
    )


def detect_author() -> str:
    """获取默认作者名称，优先读取本机 git 配置，无法获取时改用固定值。"""
    try:
        result = subprocess.run(
            ["git", "config", "--get", "user.name"],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return GIT_AUTHOR_FALLBACK
    return result.stdout.strip() or GIT_AUTHOR_FALLBACK


def unique_token(token: str, module_name: str, used: set[str]) -> str:
    """为命令分配在 locale 键中不冲突的简称。

    :param token: 原始简称。
    :param module_name: 模块名称。
    :param used: 已占用的 locale 键集合，该函数就地更新。
    :return: 可用的简称。
    """
    candidate = token
    index = 2
    while f"{module_name}.help.{candidate}" in used or f"{module_name}.message.{candidate}" in used:
        candidate = f"{token}_{index}"
        index += 1
    used.add(f"{module_name}.help.{candidate}")
    used.add(f"{module_name}.message.{candidate}")
    return candidate


def prepare_commands(plan: ModulePlan) -> list[dict[str, object]]:
    """将命令条目构建为可供模板直接渲染为源码的数据结构。

    :param plan: 模块生成参数。
    :return: 每条命令的声明、函数签名、locale 键与测试取值。
    """
    prepared: list[dict[str, object]] = []
    used: set[str] = set()
    for entry in plan.commands:
        is_default = not entry.template
        if is_default:
            used.add(f"{plan.name}.help")
            used.add(f"{plan.name}.message.hello")
        token = unique_token(entry.token, plan.name, used) if not is_default else "default"
        help_key = f"{plan.name}.help" if is_default else f"{plan.name}.help.{token}"
        message_key = f"{plan.name}.message.hello" if is_default else f"{plan.name}.message.{token}"
        params = command_params(entry.template)
        signature = "msg: Bot.MessageSession" + "".join(
            f", {param.name}: {param.annotation} = {param.default}" for param in params
        )
        declaration = "" if is_default else python_literal(f"{entry.template} {{{{I18N:{help_key}}}}}")
        prepared.append(
            {
                "token": token,
                "suffix": entry.template,
                "docs": entry.help_text,
                "help_key": help_key,
                "message_key": message_key,
                "message_text": entry.message_text,
                "declaration": declaration,
                "signature": signature,
                "message_literal": python_literal(message_key),
            }
        )
    return prepared


def prepare_test_cases(plan: ModulePlan, commands: list[dict[str, object]]) -> list[dict[str, str]]:
    """根据命令定义生成集成测试用例的数据。

    :param plan: 模块生成参数。
    :param commands: :func:`prepare_commands` 的结果。
    :return: 每个用例的简称、输入、期望文案、locale 键与说明。
    """
    cases: list[dict[str, str]] = []
    for command in commands:
        token = str(command["token"])
        # 默认命令不包含模板后缀，直接以模块名称调用，附加 default 会作为多余参数被忽略。
        example = command_example(str(command["suffix"])) or ("" if token == "default" else token)
        message_text = str(command["message_text"])
        note = _scaffold_t("cli.new.scaffold.test_note", module=plan.name, token=token)
        cases.append(
            {
                "token": token,
                "docs": _scaffold_t("cli.new.scaffold.test_doc", token=token),
                "input_literal": python_literal(f"~{plan.name} {example}".strip()),
                "expected_literal": python_literal(message_text),
                "expected_key_literal": python_literal(str(command["message_key"])),
                "note_literal": python_literal(note),
            }
        )
    return cases


def locale_entries(plan: ModulePlan, commands: list[dict[str, object]]) -> dict[str, str]:
    """生成 ``locales/zh_cn.json`` 的全部键值对，仅包含简体中文文案。

    :param plan: 模块生成参数。
    :param commands: :func:`prepare_commands` 的结果。
    :return: 键到文案的映射，键按字典序排列后写入文件。
    """
    entries: dict[str, str] = {f"{plan.name}.help.desc": plan.desc}
    for entry, command in zip(plan.commands, commands):
        entries[str(command["help_key"])] = entry.help_text
        entries[str(command["message_key"])] = entry.message_text
    if "regex" in plan.components:
        entries[f"{plan.name}.message.reply"] = _scaffold_t("cli.new.scaffold.regex_reply")
    if "schedule" in plan.components:
        entries[f"{plan.name}.message.scheduled"] = _scaffold_t("cli.new.scaffold.schedule_triggered")
    if plan.has_config:
        entries[f"config.comments.module_{plan.name}.{plan.name}_example"] = _scaffold_t(
            "cli.new.scaffold.example_config_comment", name=plan.name
        )
    return dict(sorted(entries.items()))


def api_names(plan: ModulePlan, commands: list[dict[str, object]]) -> list[str]:
    """按实际使用的组件裁剪 ``akaribot.core.api`` 的导入清单。

    :param plan: 模块生成参数。
    :param commands: :func:`prepare_commands` 的结果。
    :return: 需要导入的名称，按固定顺序排列。
    """
    names = {"module"}
    if commands or {"regex", "schedule", "hook"} & set(plan.components):
        names.add("Bot")
    if commands or {"regex", "schedule"} & set(plan.components):
        names.add("I18NContext")
    if "schedule" in plan.components:
        names.add("IntervalTrigger")
    if "hook" in plan.components:
        names.add("HookPoint")
    if "event" in plan.components:
        names.add("EventInfo")
    return [name for name in API_IMPORT_ORDER if name in names]


def template_context(plan: ModulePlan) -> dict[str, object]:
    """构造模块模板的渲染上下文。

    :param plan: 模块生成参数。
    :return: 模板变量映射。
    """
    commands = prepare_commands(plan)
    context: dict[str, object] = dict(placeholder_values(plan))
    context.update(
        {
            "aliases": plan.aliases,
            "available_for": plan.available_for,
            "exclude_from": plan.exclude_from,
            "api_names": api_names(plan, commands),
            "commands": commands,
            "test_cases": prepare_test_cases(plan, commands),
            "locale_json": json.dumps(locale_entries(plan, commands), ensure_ascii=False, indent=4),
            "has_config": plan.has_config,
            "has_database": plan.has_database,
            "has_assets": plan.has_assets,
            "has_data_dir": plan.has_data_dir,
            "with_tests": plan.with_tests,
            "has_regex": "regex" in plan.components,
            "has_schedule": "schedule" in plan.components,
            "has_hook": "hook" in plan.components,
            "has_event": "event" in plan.components,
        }
    )
    return context


def template_enabled(relative: str, plan: ModulePlan) -> bool:
    """判断指定模板文件是否需要参与本次生成。

    :param relative: 模板相对路径。
    :param plan: 模块生成参数。
    :return: 需要生成时返回 ``True``。
    """
    attribute = OPTIONAL_TEMPLATES.get(relative)
    return attribute is None or bool(getattr(plan, attribute))


def render_tree(
    *,
    root: Path,
    target: Path,
    values: dict[str, str],
    context: dict[str, object],
    enabled: Callable[[str], bool] | None = None,
    skip: frozenset[str] = frozenset(),
    force: bool = False,
    conflict_message: str = "",
) -> list[Path]:
    """渲染模板树并写入包目录，模块与适配器共用同一套渲染机制。

    :param root: 模板目录路径。
    :param target: 目标包目录路径。
    :param values: 占位符取值，用于路径与正文的替换。
    :param context: Jinja2 渲染上下文。
    :param enabled: 根据相对路径判定是否生成该文件的回调函数，``None`` 表示全部生成。
    :param skip: 仅保留在模板仓库内、生成时跳过的相对路径集合。
    :param force: 目标目录非空时是否覆盖。
    :param conflict_message: 目标目录非空且未指定 ``--force`` 时的错误提示，空字符串表示使用默认提示。
    :return: 写入磁盘的文件路径列表。
    :raises typer.BadParameter: 目标目录非空且未指定 ``--force``。
    """
    environment = Environment(
        loader=FileSystemLoader(str(root)),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
    )
    if target.exists() and any(target.iterdir()) and not force:
        raise typer.BadParameter(conflict_message or i18n.t("cli.new.module.target_not_empty", target=target))
    written: list[Path] = []
    for source in sorted(root.rglob("*")):
        if not source.is_file():
            continue
        relative = source.relative_to(root).as_posix()
        if relative in skip or (enabled is not None and not enabled(relative)):
            continue
        output_relative = fill_placeholders(relative[: -len(".j2")] if relative.endswith(".j2") else relative, values)
        destination = target / output_relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        if relative.endswith(".j2"):
            rendered = environment.get_template(relative).render(**context)
            destination.write_text(fill_placeholders(rendered, values), encoding="utf-8")
        else:
            shutil.copyfile(source, destination)
        written.append(destination)
    return written


def write_package(plan: ModulePlan, root: Path, target: Path, force: bool) -> list[Path]:
    """按模块生成参数渲染模板树并写入包目录。

    :param plan: 模块生成参数。
    :param root: 模板目录路径。
    :param target: 目标包目录路径。
    :param force: 目标目录非空时是否覆盖。
    :return: 写入磁盘的文件路径列表。
    """
    return render_tree(
        root=root,
        target=target,
        values=placeholder_values(plan),
        context=template_context(plan),
        enabled=lambda relative: template_enabled(relative, plan),
        force=force,
        conflict_message=i18n.t("cli.new.module.target_not_empty", target=target),
    )


def cli_command() -> list[str]:
    """定位当前 CLI 的调用入口参数列表。"""
    return invocation.cli_argv()


def run_module_add(target: Path, failure_message: str | None = None) -> bool:
    """尝试执行一次 ``akaribot module add -e .``。

    :param target: 包目录。
    :param failure_message: 执行失败时的完整提示，包含手动执行命令。为 ``None`` 时使用默认提示。
    :return: 成功返回 ``True``，子命令不可用或执行失败时返回 ``False``。
    """
    command = [*cli_command(), "module", "add", "-e", "."]
    try:
        result = subprocess.run(
            command,
            cwd=target,
            capture_output=True,
            text=True,
            check=False,
            stdin=subprocess.DEVNULL,
            timeout=MODULE_ADD_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        typer.echo(i18n.t("cli.new.module.add_skipped", error=error))
        return False
    if result.returncode != 0:
        typer.echo(
            failure_message if failure_message is not None else i18n.t("cli.new.module.add_failed", target=target)
        )
        return False
    if result.stdout.strip():
        typer.echo(result.stdout.strip())
    return True


def adapter_class_name(platform_name: str) -> str:
    """生成类名前缀，大写开头的有效标识符保持原样，其余按 ``_`` 分段转换为大驼峰格式。"""
    if platform_name[:1].isupper() and platform_name.isidentifier():
        return platform_name
    return camel_case(platform_name)


def adapter_placeholder_values(plan: AdapterPlan) -> dict[str, str]:
    """生成适配器模板的占位符映射，键名沿用 ``templates/module/`` 的 5 项约定。

    :param plan: 适配器生成参数。
    :return: 占位符到取值的映射。
    """
    return {
        "module_name": plan.name,
        "module_class": adapter_class_name(plan.platform_name),
        "module_desc": plan.desc,
        "author": plan.author,
        "license": plan.license,
    }


def validate_adapter_name(name: str) -> None:
    """校验适配器名称是否可用作包名、entry point 名称与 TOML 键名。

    :param name: 适配器名称。
    :raises typer.BadParameter: 名称不符合规范。
    """
    if not MODULE_NAME_PATTERN.match(name) or keyword.iskeyword(name):
        raise typer.BadParameter(i18n.t("cli.new.adapter.invalid_name"))


def validate_platform_name(name: str) -> None:
    """校验平台显示名称，要求以字母开头，其后仅允许字母、数字与下划线。

    :param name: 平台显示名称。
    :raises typer.BadParameter: 名称不符合规范。
    """
    if not PLATFORM_NAME_PATTERN.match(name):
        raise typer.BadParameter(i18n.t("cli.new.adapter.invalid_platform_name"))


def parse_feature(value: str) -> tuple[str, bool]:
    """解析单个 ``--feature`` 取值，形如 ``support_image`` 或 ``support_image=false``。

    :param value: 命令行取值。
    :return: 能力名称与启用状态。
    :raises typer.BadParameter: 取值格式无效。
    """
    match = FEATURE_PATTERN.match(value.strip())
    if match is None:
        raise typer.BadParameter(i18n.t("cli.new.adapter.invalid_feature", value=value))
    return match.group(1), match.group(2) != "false"


def field_default(annotation: str, raw: str) -> str:
    """将默认值文本转换为对应类型的 Python 字面量。

    :param annotation: 类型名称，取值来自 ``FIELD_TYPES``。
    :param raw: 默认值文本，空字符串表示使用该类型的默认空值（例如 ``0``、``0.0``、``False``、``[]`` 或空字符串）。
    :return: 可直接写入 ``config.py`` 的字面量。
    :raises ValueError: 文本无法按该类型解析。
    """
    text = raw.strip()
    if annotation == "bool":
        return "True" if text.lower() in TRUTHY_VALUES else "False"
    if annotation == "int":
        return str(int(text)) if text else "0"
    if annotation == "float":
        return repr(float(text)) if text else "0.0"
    if annotation == "list":
        return "[" + ", ".join(python_literal(item.strip()) for item in raw.split(",") if item.strip()) + "]"
    return python_literal(raw)


def parse_field(value: str) -> ConfigField:
    """解析单个 ``--field`` 取值，形如 ``字段名称[:类型][=默认值]``。

    :param value: 命令行取值。
    :return: 配置字段声明。
    :raises typer.BadParameter: 取值格式无效。
    """
    match = FIELD_PATTERN.match(value.strip())
    annotation = match.group(2) if match else None
    if match is None or (annotation is not None and annotation not in FIELD_TYPES):
        raise typer.BadParameter(i18n.t("cli.new.adapter.invalid_field", value=value))
    annotation = annotation or "str"
    try:
        default = field_default(annotation, match.group(3) or "")
    except ValueError as error:
        raise typer.BadParameter(i18n.t("cli.new.adapter.invalid_field", value=value)) from error
    return ConfigField(match.group(1), annotation, default)


def parse_credential_field(value: str) -> ConfigField:
    """解析单个 ``--credential-field`` 取值，仅接受字段名称。

    :param value: 命令行取值。
    :return: 登录信息字段声明，类型固定为 ``str``，默认为空字符串。
    :raises typer.BadParameter: 字段名称不符合规范。
    """
    name = value.strip()
    if not MODULE_NAME_PATTERN.match(name):
        raise typer.BadParameter(i18n.t("cli.new.adapter.invalid_credential", value=value))
    return ConfigField(name, "str", python_literal(""))


def resolve_adapter_features(values: list[str]) -> list[tuple[str, bool]]:
    """解析平台能力选项，同名项以最后一条为准，结果为空时使用默认能力集。

    :param values: ``--feature`` 取值或交互输入拆分的条目。
    :return: 能力名称与启用状态列表，按首次出现顺序排列。
    """
    resolved: dict[str, bool] = {}
    for value in values:
        feature_name, enabled = parse_feature(value)
        resolved[feature_name] = enabled
    if not resolved:
        return [(feature_name, True) for feature_name in ADAPTER_DEFAULT_FEATURES]
    return list(resolved.items())


def ask_entries(confirm_question: str, question: str, default: str = "") -> list[str]:
    """交互式逐条录入取值，直至结束添加。

    :param confirm_question: 是否继续添加的提问文本。
    :param question: 单条取值的提问文本。
    :param default: 单条取值的默认值。
    :return: 录入的取值列表。
    """
    entries: list[str] = []
    while typer.confirm(confirm_question, default=not entries):
        entry = typer.prompt(question, default=default).strip()
        if entry:
            entries.append(entry)
    return entries


def collect_adapter_plan(
    *,
    name: str | None,
    platform_name: str | None,
    desc: str | None,
    author: str | None,
    license: str | None,
    features: list[str],
    has_config: bool | None,
    fields: list[str],
    credential_fields: list[str],
    non_interactive: bool,
) -> AdapterPlan:
    """按固定顺序收集适配器生成参数，交互模式逐项提问，非交互模式使用命令行选项与默认值。

    :return: 适配器生成参数。
    """
    if name is None:
        if non_interactive:
            raise typer.BadParameter(i18n.t("cli.new.adapter.name_required"))
        name = typer.prompt(i18n.t("cli.new.adapter.prompt_name"))
    validate_adapter_name(name)

    platform_name = prompt_text(
        platform_name,
        i18n.t("cli.new.adapter.prompt_platform_name"),
        camel_case(name),
        non_interactive,
    )
    validate_platform_name(platform_name)
    desc = prompt_text(
        desc,
        i18n.t("cli.new.adapter.prompt_desc"),
        i18n.t("cli.new.adapter.desc_default", name=platform_name),
        non_interactive,
    )
    author = prompt_text(author, i18n.t("cli.new.adapter.prompt_author"), detect_author(), non_interactive)
    license = prompt_text(license, i18n.t("cli.new.adapter.prompt_license"), DEFAULT_LICENSE, non_interactive)

    selected = prompt_list(
        features,
        i18n.t("cli.new.adapter.prompt_features"),
        list(ADAPTER_DEFAULT_FEATURES),
        non_interactive,
    )
    # 指定字段即隐含启用配置，避免 --field / --credential-field 被静默丢弃。
    with_fields = bool(fields or credential_fields)
    has_config = prompt_flag(has_config, i18n.t("cli.new.adapter.prompt_config"), with_fields, non_interactive)
    if with_fields and not has_config:
        raise typer.BadParameter(i18n.t("cli.new.adapter.config_required"))
    if has_config and not fields and not non_interactive:
        fields = ask_entries(i18n.t("cli.new.adapter.prompt_add_field"), i18n.t("cli.new.adapter.prompt_field"))
    if has_config and not credential_fields and not non_interactive:
        credential_fields = ask_entries(
            i18n.t("cli.new.adapter.prompt_add_credential"),
            i18n.t("cli.new.adapter.prompt_credential"),
            default=f"{name}{CREDENTIAL_DEFAULT_SUFFIX}",
        )

    return AdapterPlan(
        name=name,
        platform_name=platform_name,
        desc=desc,
        author=author,
        license=license,
        features=resolve_adapter_features(selected),
        has_config=has_config,
        config_fields=[parse_field(value) for value in fields],
        credential_fields=[parse_credential_field(value) for value in credential_fields],
    )


def config_field_entries(fields: list[ConfigField]) -> list[dict[str, str]]:
    """将配置字段转换为可供模板直接渲染为源码的数据结构。

    :param fields: 常规配置字段或登录信息字段。
    :return: 每项的字段名称、类型标注与默认值字面量。
    """
    return [{"name": item.name, "annotation": item.annotation, "default": item.default} for item in fields]


def adapter_locale_entries(plan: AdapterPlan) -> dict[str, str]:
    """生成 ``locales/zh_cn.json`` 的全部键值对，仅包含简体中文文案。

    常规字段的配置注释位于基础配置表中，登录信息字段的表名由 ``CFGManager`` 追加 ``_secret`` 后缀生成。

    :param plan: 适配器生成参数。
    :return: 键到文案的映射，键按字典序排列后写入文件。
    """
    entries: dict[str, str] = {}
    for item in plan.config_fields:
        entries[f"config.comments.bot_{plan.name}.{item.name}"] = _scaffold_t(
            "cli.new.scaffold.adapter_config_comment", platform=plan.platform_name, field=item.name
        )
    for item in plan.credential_fields:
        entries[f"config.comments.bot_{plan.name}_secret.{item.name}"] = _scaffold_t(
            "cli.new.scaffold.adapter_credential_comment", platform=plan.platform_name
        )
    return dict(sorted(entries.items()))


def adapter_template_context(plan: AdapterPlan) -> dict[str, object]:
    """构造适配器模板的渲染上下文。

    :param plan: 适配器生成参数。
    :return: 模板变量映射。
    """
    context: dict[str, object] = dict(adapter_placeholder_values(plan))
    context.update(
        {
            "platform_name": plan.platform_name,
            "features": [{"name": feature_name, "value": str(enabled)} for feature_name, enabled in plan.features],
            "config_fields": config_field_entries(plan.config_fields),
            "credential_fields": config_field_entries(plan.credential_fields),
            "credential_fields_toml": json.dumps([item.name for item in plan.credential_fields]),
            "has_config": plan.has_config,
            "locale_json": json.dumps(adapter_locale_entries(plan), ensure_ascii=False, indent=4),
        }
    )
    return context


def adapter_template_enabled(relative: str, plan: AdapterPlan) -> bool:
    """判断指定适配器模板文件是否需要参与本次生成。

    :param relative: 模板相对路径。
    :param plan: 适配器生成参数。
    :return: 需要生成时返回 ``True``。
    """
    attribute = ADAPTER_OPTIONAL_TEMPLATES.get(relative)
    return attribute is None or bool(getattr(plan, attribute))


def write_adapter_package(plan: AdapterPlan, root: Path, target: Path, force: bool) -> list[Path]:
    """按适配器生成参数渲染模板树并写入包目录。

    :param plan: 适配器生成参数。
    :param root: 模板目录路径。
    :param target: 目标包目录路径。
    :param force: 目标目录非空时是否覆盖。
    :return: 写入磁盘的文件路径列表。
    """
    return render_tree(
        root=root,
        target=target,
        values=adapter_placeholder_values(plan),
        context=adapter_template_context(plan),
        enabled=lambda relative: adapter_template_enabled(relative, plan),
        skip=ADAPTER_TEMPLATE_SKIP,
        force=force,
        conflict_message=i18n.t("cli.new.adapter.target_not_empty", target=target),
    )


@app.command("adapter", help=i18n.t("cli.new.adapter.help"))
def new_adapter(
    name: str | None = typer.Argument(None, help=i18n.t("cli.new.adapter.name_argument")),
    directory: Path = typer.Option(Path("."), "--dir", "-d", help=i18n.t("cli.new.adapter.dir_option")),
    template_dir: Path | None = typer.Option(
        None, "--template-dir", help=i18n.t("cli.new.adapter.template_dir_option")
    ),
    platform_name: str | None = typer.Option(
        None, "--platform-name", help=i18n.t("cli.new.adapter.platform_name_option")
    ),
    desc: str | None = typer.Option(None, "--desc", help=i18n.t("cli.new.adapter.desc_option")),
    author: str | None = typer.Option(None, "--author", help=i18n.t("cli.new.adapter.author_option")),
    license: str | None = typer.Option(None, "--license", help=i18n.t("cli.new.adapter.license_option")),
    feature: list[str] = typer.Option([], "--feature", help=i18n.t("cli.new.adapter.feature_option")),
    with_config: bool | None = typer.Option(None, "--config/--no-config", help=i18n.t("cli.new.adapter.config_option")),
    field: list[str] = typer.Option([], "--field", help=i18n.t("cli.new.adapter.field_option")),
    credential_field: list[str] = typer.Option(
        [], "--credential-field", help=i18n.t("cli.new.adapter.credential_option")
    ),
    non_interactive: bool = typer.Option(
        False, "--non-interactive", help=i18n.t("cli.new.adapter.non_interactive_option")
    ),
    add: bool = typer.Option(True, "--add/--no-add", help=i18n.t("cli.new.adapter.add_option")),
    force: bool = typer.Option(False, "--force", help=i18n.t("cli.new.adapter.force_option")),
) -> None:
    """生成适配器包。"""
    plan = collect_adapter_plan(
        name=name,
        platform_name=platform_name,
        desc=desc,
        author=author,
        license=license,
        features=feature,
        has_config=with_config,
        fields=field,
        credential_fields=credential_field,
        non_interactive=non_interactive,
    )
    root = template_root(
        template_dir,
        ADAPTER_TEMPLATE_RELATIVE,
        ADAPTER_TEMPLATE_MARKER,
        i18n.t("cli.new.adapter.template_missing", marker=ADAPTER_TEMPLATE_MARKER, env=TEMPLATE_DIR_ENV),
    )
    target = (directory / f"akari-bot-adapter-{plan.name}").resolve()
    written = write_adapter_package(plan, root, target, force)
    typer.echo(i18n.t("cli.new.adapter.generated", count=len(written), target=target))
    for path in written:
        typer.echo(f"  {path.relative_to(target)}")
    if add:
        # 失败提示（包含手动命令）由 run_module_add 输出，此处无需重复输出命令。
        run_module_add(target, i18n.t("cli.new.adapter.add_failed", target=target))
    typer.echo(i18n.t("cli.new.adapter.next_steps"))


@app.command("module", help=i18n.t("cli.new.module.help"))
def new_module(
    name: str | None = typer.Argument(None, help=i18n.t("cli.new.module.name_argument")),
    directory: Path = typer.Option(Path("."), "--dir", "-d", help=i18n.t("cli.new.module.dir_option")),
    template_dir: Path | None = typer.Option(None, "--template-dir", help=i18n.t("cli.new.module.template_dir_option")),
    alias: list[str] = typer.Option([], "--alias", help=i18n.t("cli.new.module.alias_option")),
    desc: str | None = typer.Option(None, "--desc", help=i18n.t("cli.new.module.desc_option")),
    author: str | None = typer.Option(None, "--author", help=i18n.t("cli.new.module.author_option")),
    license: str | None = typer.Option(None, "--license", help=i18n.t("cli.new.module.license_option")),
    platform: list[str] = typer.Option([], "--platform", help=i18n.t("cli.new.module.platform_option")),
    exclude_platform: list[str] = typer.Option(
        [], "--exclude-platform", help=i18n.t("cli.new.module.exclude_platform_option")
    ),
    component: list[str] = typer.Option([], "--component", help=i18n.t("cli.new.module.component_option")),
    command: list[str] = typer.Option([], "--command", help=i18n.t("cli.new.module.command_option")),
    with_config: bool | None = typer.Option(None, "--config/--no-config", help=i18n.t("cli.new.module.config_option")),
    with_database: bool | None = typer.Option(
        None, "--database/--no-database", help=i18n.t("cli.new.module.database_option")
    ),
    with_assets: bool | None = typer.Option(None, "--assets/--no-assets", help=i18n.t("cli.new.module.assets_option")),
    with_data_dir: bool | None = typer.Option(
        None, "--data-dir/--no-data-dir", help=i18n.t("cli.new.module.data_dir_option")
    ),
    with_tests: bool | None = typer.Option(None, "--tests/--no-tests", help=i18n.t("cli.new.module.tests_option")),
    non_interactive: bool = typer.Option(
        False, "--non-interactive", help=i18n.t("cli.new.module.non_interactive_option")
    ),
    add: bool = typer.Option(True, "--add/--no-add", help=i18n.t("cli.new.module.add_option")),
    force: bool = typer.Option(False, "--force", help=i18n.t("cli.new.module.force_option")),
) -> None:
    """生成模块包。"""
    plan = collect_plan(
        name=name,
        desc=desc,
        author=author,
        license=license,
        aliases=alias,
        platforms=platform,
        excluded_platforms=exclude_platform,
        components=component,
        commands=command,
        has_config=with_config,
        has_database=with_database,
        has_assets=with_assets,
        has_data_dir=with_data_dir,
        with_tests=with_tests,
        non_interactive=non_interactive,
    )
    if plan.with_tests and not plan.commands:
        typer.echo(i18n.t("cli.new.module.skip_tests_no_command"))
        plan.with_tests = False

    root = template_root(template_dir)
    target = (directory / f"akari-bot-module-{plan.name}").resolve()
    written = write_package(plan, root, target, force)
    typer.echo(i18n.t("cli.new.module.generated", count=len(written), target=target))
    for path in written:
        typer.echo(f"  {path.relative_to(target)}")
    if add:
        run_module_add(target)


if __name__ == "__main__":
    app()
