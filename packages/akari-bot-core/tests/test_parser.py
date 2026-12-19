"""akaribot.core.builtins.parser 命令解析单元测试。"""

from types import SimpleNamespace
from typing import Annotated

from akaribot.core.builtins.parser.args import (
    ArgumentPattern,
    ChoicePattern,
    DescPattern,
    OptionalPattern,
    parse_template,
    templates_to_str,
)
from akaribot.core.builtins.parser.command import CommandParser, _split_command, command_allows_parallel
from akaribot.core.builtins.parser.message import (
    _build_command_kwargs,
    _command_declares_parallel,
    _resolve_parsed_value,
)
from akaribot.core.builtins.message.elements import MarkdownElement
from akaribot.core.builtins.bot import Bot
from akaribot.core.constants.exceptions import InvalidCommandFormatError, InvalidTemplatePattern
from akaribot.core.i18n import Locale
from akaribot.testing import func_case, Tester
from akaribot.core.types import Choice, Module, Param
from akaribot.core.types.module.component_meta import CommandMeta


def _test_parse_template_choice():
    required = parse_template(["set (user|group) <target>"])
    optional = parse_template(["mode [on|off]"])
    if len(required) != 1 or len(optional) != 1:
        return False
    required_choice = [arg for arg in required[0].args if isinstance(arg, ChoicePattern)]
    optional_choice = [arg for arg in optional[0].args if isinstance(arg, ChoicePattern)]
    return (
        len(required_choice) == 1
        and required_choice[0].options == ["user", "group"]
        and not required_choice[0].optional
        and len(optional_choice) == 1
        and optional_choice[0].options == ["on", "off"]
        and optional_choice[0].optional
    )


def _test_parse_template_rejects_broken_choice():
    for template in ("set (user|)", "set (|group)", "set (user|group", "set user|group", "set ()"):
        try:
            parse_template([template])
        except InvalidTemplatePattern:
            continue
        return False
    return True


def _build_choice_parser():
    module = Module.assign(module_name="parser-test", alias=None, recommend_modules=None, developers=None)
    module.command_list.add(
        CommandMeta(command_template=parse_template(["set (user|group) <target>", "mode [on|off]"]))
    )
    return CommandParser(module, ["~"], module_name=module.module_name)


def _test_command_parser_required_choice():
    parser = _build_choice_parser()
    parsed = parser.parse("parser-test set group alice")[1]
    try:
        parser.parse("parser-test set player alice")
    except InvalidCommandFormatError:
        rejected = True
    else:
        rejected = False
    return parsed["group"] is True and parsed["<target>"] == "alice" and rejected


def _test_command_parser_optional_choice():
    parser = _build_choice_parser()
    chosen = parser.parse("parser-test mode off")[1]
    omitted = parser.parse("parser-test mode")[1]
    return chosen["off"] is True and "on" not in chosen and "on" not in omitted and "off" not in omitted


def _test_command_parser_optional_choice_only_template():
    module = Module.assign(module_name="parser-test", alias=None, recommend_modules=None, developers=None)
    module.command_list.add(CommandMeta(command_template=parse_template(["[true|false] {{I18N:core.help.mute}}"])))
    parser = CommandParser(module, ["~"], module_name=module.module_name)
    query = parser.parse("parser-test")
    enabled = parser.parse("parser-test true")[1]
    disabled = parser.parse("parser-test false")[1]
    return (
        query is not None
        and query[0] is not None
        and query[1] is None
        and enabled["true"] is True
        and "false" not in enabled
        and disabled["false"] is True
        and "true" not in disabled
    )


def _test_parse_template_optional():
    try:
        templates = parse_template(["<arg> [-o <output>]"])
        if len(templates) != 1:
            return False
        template = templates[0]
        arg_count = sum(1 for a in template.args if isinstance(a, ArgumentPattern))
        opt_count = sum(1 for a in template.args if isinstance(a, OptionalPattern))
        if arg_count != 1:
            return False
        if opt_count != 1:
            return False
        return True
    except Exception:
        return False


def _test_parse_template_rejects_multi_character_short_option():
    try:
        parse_template(["[-abc]"])
    except InvalidTemplatePattern:
        return parse_template(["[-a]"]) and parse_template(["[--abc]"])
    except Exception:
        return False
    return False


def _test_parse_template_description():
    try:
        templates = parse_template(["<arg> {This is a description}"])
        if len(templates) != 1:
            return False
        template = templates[0]
        desc_count = sum(1 for a in template.args if isinstance(a, DescPattern))
        if desc_count != 1:
            return False
        return True
    except Exception:
        return False


def _test_parse_template_variadic():
    try:
        templates = parse_template(["<command> ..."])
        if len(templates) != 1:
            return False
        template = templates[0]
        variadic = [a for a in template.args if isinstance(a, ArgumentPattern) and a.name == "..."]
        if len(variadic) != 1:
            return False
        return True
    except Exception:
        return False


def _test_templates_to_str_with_desc():
    try:
        templates = parse_template(["<arg> {Description}"])
        result = templates_to_str(templates, with_desc=True)
        if len(result) != 1:
            return False
        if "Description" not in result[0]:
            return False
        return True
    except Exception:
        return False


def _test_templates_to_str_choice():
    return templates_to_str(parse_template(["set (user|group) <target>", "mode [on|off]"])) == [
        "set (user|group) <target>",
        "mode [on|off]",
    ]


def _test_default_command_help_doc():
    expected_json = {"args": [{"args": "~self-command", "desc": ""}], "options": []}
    for has_doc in (False, True):
        module = Module.assign(
            module_name="self-command", alias=None, recommend_modules=None, developers=None, doc=has_doc
        )
        module.command_list.add(CommandMeta())
        parser = CommandParser(module, ["~"], module_name=module.module_name)
        if parser.return_formatted_help_doc() != "~self-command" or parser.return_json_help_doc() != expected_json:
            return False
    return True


def _test_command_parser_preserves_backslashes():
    module = Module.assign(module_name="parser-test", alias=None, recommend_modules=None, developers=None)
    module.command_list.add(CommandMeta(command_template=parse_template(["add-regex <pattern>"])))
    parser = CommandParser(module, ["~"], module_name=module.module_name)

    unquoted = parser.parse(r"parser-test add-regex https://example\.test/\d+\\suffix")[1]
    quoted = parser.parse(r'parser-test add-regex "https://example\.test/a b"')[1]

    return (
        unquoted["<pattern>"] == r"https://example\.test/\d+\\suffix"
        and quoted["<pattern>"] == r"https://example\.test/a b"
    )


def _test_command_parser_preserves_newlines():
    module = Module.assign(module_name="parser-test", alias=None, recommend_modules=None, developers=None)
    module.command_list.add(
        CommandMeta(command_template=parse_template(["note <text>", "search [<text>] [-p <page>]"]))
    )
    parser = CommandParser(module, ["~"], module_name=module.module_name)

    plain = parser.parse("parser-test note line1\nline2")[1]
    blank_line = parser.parse("parser-test note line1\n\nline2")[1]
    quoted = parser.parse('parser-test note "line1\nline2"')[1]
    after_option = parser.parse("parser-test search -p 2\nline1\nline2")[1]

    return (
        plain["<text>"] == "line1\nline2"
        and blank_line["<text>"] == "line1\n\nline2"
        and quoted["<text>"] == "line1\nline2"
        and after_option["<text>"] == "line1\nline2"
        and after_option["-p"] == {"<page>": "2"}
        and _split_command('parser-test note "line1\nline2"') == ["parser-test", "note", "line1\nline2"]
    )


def _test_command_parser_keeps_restricted_commands():
    module = Module.assign(module_name="parser-test", alias=None, recommend_modules=None, developers=None)
    module.command_list.add(CommandMeta(command_template=parse_template(["list"])))
    module.command_list.add(CommandMeta(command_template=parse_template(["purge <count>"]), required_superuser=True))
    msg = SimpleNamespace(
        session_info=SimpleNamespace(
            locale=None,
            prefixes=["~"],
            target_from="TEST|Group",
            client_name="TEST",
            sender_id="TEST|1",
        ),
        check_super_user=lambda: False,
    )

    filtered_parser = CommandParser(module, ["~"], module_name=module.module_name, msg=msg)
    try:
        filtered_parser.parse("parser-test purge 3")
    except InvalidCommandFormatError:
        pass
    else:
        return False

    execution_parser = CommandParser(module, ["~"], module_name=module.module_name, msg=msg, include_restricted=True)
    restricted = execution_parser.parse("parser-test purge 3")
    public = execution_parser.parse("parser-test list")
    return restricted[0].required_superuser and restricted[1]["<count>"] == "3" and not public[0].required_superuser


def _build_option_parser():
    module = Module.assign(module_name="parser-test", alias=None, recommend_modules=None, developers=None)
    module.command_list.add(
        CommandMeta(command_template=parse_template(["search <keyword> [-p <page>]", "rc [--legacy]"]))
    )
    return CommandParser(module, ["~"], module_name=module.module_name)


def _test_command_parser_option_terminator():
    parser = _build_option_parser()

    escaped = parser.parse("parser-test search -- -p")[1]
    mixed = parser.parse("parser-test search -p 3 -- -v")[1]
    repeated = parser.parse("parser-test search -- -- -p")[1]

    return (
        escaped["-p"] is False
        and escaped["<keyword>"] == "-p"
        and mixed["-p"] == {"<page>": "3"}
        and mixed["<keyword>"] == "-v"
        and repeated["-p"] is False
        and repeated["<keyword>"] == "-- -p"
    )


def _test_command_parser_option_inline_value():
    parser = _build_option_parser()

    plain = parser.parse("parser-test search hello -p 3")[1]
    short = parser.parse("parser-test search hello -p=3")[1]
    quoted = parser.parse('parser-test search hello -p="5 1"')[1]
    empty = parser.parse("parser-test search hello -p=")[1]

    return (
        short["-p"] == {"<page>": "3"}
        and short["<keyword>"] == "hello"
        and short["-p"] == plain["-p"]
        and quoted["-p"] == {"<page>": "5 1"}
        and quoted["<keyword>"] == "hello"
        and empty["-p"] == {"<page>": ""}
        and empty["<keyword>"] == "hello"
    )


def _test_command_parser_option_missing_value():
    parser = _build_option_parser()

    missing = parser.parse("parser-test search hello -p")[1]
    bool_flag = parser.parse("parser-test rc --legacy")[1]
    bool_inline = parser.parse("parser-test rc --legacy=1")[1]

    return (
        missing["-p"] is False
        and missing["<keyword>"] == "hello -p"
        and bool_flag["--legacy"] is True
        and bool_inline["--legacy"] is False
    )


def _test_split_command_quotes():
    return (
        _split_command('parser-test add-regex "multi word" -t') == ["parser-test", "add-regex", "multi word", "-t"]
        and _split_command('parser-test add-regex {"a": "b"}') == ["parser-test", "add-regex", '{"a":', '"b"}']
        and _split_command('parser-test add-regex a"b"c') == ["parser-test", "add-regex", 'a"b"c']
        and _split_command("parser-test add-regex 'multi word'") == ["parser-test", "add-regex", "multi word"]
        and _split_command('parser-test add-regex "unbalanced') == ["parser-test", "add-regex", '"unbalanced']
        and _split_command(r"parser-test add-regex https://example\.test/\d+")
        == [
            "parser-test",
            "add-regex",
            r"https://example\.test/\d+",
        ]
    )


def _test_split_command_option_quotes():
    return (
        _split_command('parser-test search --foo="a b"') == ["parser-test", "search", "--foo=a b"]
        and _split_command("parser-test search --lang='zh cn'") == ["parser-test", "search", "--lang=zh cn"]
        and _split_command("parser-test search -p='3 1'") == ["parser-test", "search", "-p=3 1"]
        and _split_command('parser-test search --foo="a b"c') == ["parser-test", "search", '--foo="a', 'b"c']
        and _split_command('parser-test search key="a b"') == ["parser-test", "search", 'key="a', 'b"']
        and _split_command("parser-test search --foo='a b") == ["parser-test", "search", "--foo='a", "b"]
    )


async def _test_error_detail_markdown_format():
    session_info = SimpleNamespace(support_markdown=True)
    chain = await Bot.Hook.trigger(
        "parser_errors.format_error_detail",
        session_info=session_info,
        args={"text": "failure: `value`"},
    )
    return (
        len(chain.values) == 1
        and isinstance(chain.values[0], MarkdownElement)
        and chain.values[0].text == "```\nfailure: `value`\n```"
        and chain.values[0].allow_parse is False
    )


def _test_resolve_parsed_value():
    cases = [
        ({"<pagename>": "abc"}, "pagename", (True, "abc")),
        ({"list": True}, "list", (True, True)),
        ({"-b": True}, "b", (True, True)),
        ({"-b": False}, "b", (True, False)),
        ({"--foo": {"<bar>": "baz"}}, "foo", (True, "baz")),
        ({"--no-cover": True}, "no_cover", (True, True)),
        ({"--legacy": False}, "legacy", (True, False)),
        ({"-p": {"<page>": "3"}}, "page", (True, "3")),
        ({"-p": {"<page>": "1 3"}}, "page", (True, "1 3")),
        ({}, "missing", (False, None)),
    ]
    for parsed_msg, param_name, expected in cases:
        if _resolve_parsed_value(param_name, parsed_msg) != expected:
            return False
    return True


def _test_build_command_kwargs():

    class FakeBot:
        class MessageSession:
            pass

    async def command(msg: FakeBot.MessageSession, b: bool = False, foo: str | None = None, page: int = 1):
        pass

    async def single(msg: FakeBot.MessageSession):
        pass

    async def toggle(msg: FakeBot.MessageSession, v: Choice(bool) = None):
        pass

    async def switch(msg: FakeBot.MessageSession, source: Choice(str) = None):
        pass

    async def annotated_toggle(msg: FakeBot.MessageSession, v: Annotated[bool | None, Choice()] = None):
        pass

    async def mapped(msg: FakeBot.MessageSession, value: Annotated[str | None, Param("<id>")] = None):
        pass

    command_meta = SimpleNamespace(function=command)
    single_meta = SimpleNamespace(function=single)
    toggle_meta = SimpleNamespace(function=toggle)
    switch_meta = SimpleNamespace(function=switch)
    annotated_toggle_meta = SimpleNamespace(function=annotated_toggle)
    mapped_meta = SimpleNamespace(function=mapped)

    provided = SimpleNamespace(parsed_msg={"-b": True, "--foo": {"<bar>": "baz"}, "-p": {"<page>": "3"}})
    if _build_command_kwargs(command_meta, provided, FakeBot) != {
        "msg": provided,
        "b": True,
        "foo": "baz",
        "page": 3,
    }:
        return False

    missing = SimpleNamespace(parsed_msg={"-b": False, "--foo": False, "-p": False})
    if _build_command_kwargs(command_meta, missing, FakeBot) != {
        "msg": missing,
        "b": False,
        "foo": None,
        "page": 1,
    }:
        return False

    single_msg = SimpleNamespace(parsed_msg={"-b": True})
    if _build_command_kwargs(single_meta, single_msg, FakeBot) != {"msg": single_msg}:
        return False

    enabled_choice = SimpleNamespace(parsed_msg={"true": True}, parsed_choices=["true"])
    if _build_command_kwargs(toggle_meta, enabled_choice, FakeBot)["v"] is not True:
        return False
    disabled_choice = SimpleNamespace(parsed_msg={"false": True}, parsed_choices=["false"])
    if _build_command_kwargs(toggle_meta, disabled_choice, FakeBot)["v"] is not False:
        return False
    omitted_choice = SimpleNamespace(parsed_msg={"toggle": True}, parsed_choices=[])
    if _build_command_kwargs(toggle_meta, omitted_choice, FakeBot)["v"] is not None:
        return False
    if _build_command_kwargs(toggle_meta, SimpleNamespace(parsed_msg=None), FakeBot)["v"] is not None:
        return False
    switch_choice = SimpleNamespace(parsed_msg={}, parsed_choices=["lx"])
    if _build_command_kwargs(switch_meta, switch_choice, FakeBot)["source"] != "lx":
        return False
    if _build_command_kwargs(annotated_toggle_meta, enabled_choice, FakeBot)["v"] is not True:
        return False
    if _build_command_kwargs(annotated_toggle_meta, disabled_choice, FakeBot)["v"] is not False:
        return False
    if _build_command_kwargs(annotated_toggle_meta, omitted_choice, FakeBot)["v"] is not None:
        return False
    mapped_value = SimpleNamespace(parsed_msg={"<id>": "42"})
    if _build_command_kwargs(mapped_meta, mapped_value, FakeBot)["value"] != "42":
        return False

    return True


def _make_parallel_probe_msg(trigger_msg: str):
    session_info = SimpleNamespace(
        locale=Locale("zh_cn"),
        target_from="TEST",
        sender_id="TEST|parallel-user",
        prefixes=["~"],
    )
    return SimpleNamespace(session_info=session_info, trigger_msg=trigger_msg, check_super_user=lambda: False)


def _build_parallel_probe_module(module_name: str, parallel: bool):
    module = Module.assign(
        module_name=module_name,
        alias=None,
        recommend_modules=None,
        developers=None,
        base=True,
    )
    module.command_list.add(
        CommandMeta(function=lambda: None, command_template=parse_template(["fetch"]), parallel=parallel)
    )
    module.command_list.add(CommandMeta(function=lambda: None, command_template=parse_template(["run"])))
    return module


def _test_command_allows_parallel():
    module = _build_parallel_probe_module("__parallel_probe", parallel=True)
    if not command_allows_parallel(_make_parallel_probe_msg("__parallel_probe fetch"), module, "__parallel_probe"):
        return False
    for trigger_msg in ("__parallel_probe run", "__parallel_probe unknown", "__parallel_probe"):
        if command_allows_parallel(_make_parallel_probe_msg(trigger_msg), module, "__parallel_probe"):
            return False

    plain = _build_parallel_probe_module("__plain_probe", parallel=False)
    if command_allows_parallel(_make_parallel_probe_msg("__plain_probe fetch"), plain, "__plain_probe"):
        return False

    modules = {"__parallel_probe": module, "__plain_probe": plain}
    if not _command_declares_parallel(_make_parallel_probe_msg("__parallel_probe fetch"), modules, "__parallel_probe"):
        return False
    if _command_declares_parallel(_make_parallel_probe_msg("__parallel_probe run"), modules, "__parallel_probe"):
        return False
    # 模块未声明并行命令时直接提前返回，未知模块跳过锁判定。
    if _command_declares_parallel(_make_parallel_probe_msg("__plain_probe fetch"), modules, "__plain_probe"):
        return False
    if _command_declares_parallel(_make_parallel_probe_msg("__missing fetch"), modules, "__missing"):
        return False
    return True


def _test_command_parser_static_cache_and_dynamic_default_locale():
    from unittest.mock import patch

    from akaribot.core.config.base import BaseConfig

    module = _build_parallel_probe_module("__cache_probe", parallel=True)
    first = CommandParser(module, ["~"], module_name="__cache_probe")
    second = CommandParser(module, ["~"], module_name="__cache_probe")
    if first.args is not second.args or first._filtered_args is not second._filtered_args:
        return False

    # 新增命令模板后静态缓存立即失效并重新构建。
    module.command_list.add(CommandMeta(function=lambda: None, command_template=parse_template(["extra <name>"])))
    third = CommandParser(module, ["~"], module_name="__cache_probe")
    if third.args is first.args or len(third._filtered_args) != len(first._filtered_args) + 1:
        return False

    with patch.object(BaseConfig, "default_locale", "en_us"):
        en_parser = CommandParser(module, ["~"], module_name="__cache_probe")
    with patch.object(BaseConfig, "default_locale", "zh_cn"):
        zh_parser = CommandParser(module, ["~"], module_name="__cache_probe")
    return en_parser.lang.locale == "en_us" and zh_parser.lang.locale == "zh_cn"


async def _test_single_message_parser_parses_command_once():
    from unittest.mock import AsyncMock, patch

    from akaribot.core.builtins.parser.command import command_allows_without_enable
    from akaribot.core.builtins.parser.hooks import (
        Continue,
        HookPoint,
        ParserHookExecutor,
        build_subscription,
    )
    from akaribot.core.builtins.parser.message import parser as run_parser
    from akaribot.core.constants.exceptions import SessionFinished
    from akaribot.core.loader import ModulesManager
    from akaribot.core.types.module.component_meta import HookMeta

    module_name = "__single_parse_probe"
    captured = []

    async def handle_b50(session: Bot.MessageSession, mode: str):
        captured.append(mode)
        raise SessionFinished(session.sent)

    module = Module.assign(
        module_name=module_name,
        alias=None,
        recommend_modules=None,
        developers=None,
        base=True,
    )
    module._db_load = True
    module.command_list.add(
        CommandMeta(
            function=handle_b50,
            command_template=parse_template(["b50 <mode>"]),
            parallel=True,
            available_without_enable=True,
        )
    )

    # 模拟 COMMAND_BEFORE_PARSE 策略调用 command_allows_without_enable 的完整调用流程。
    async def policy_check(ctx):
        command_allows_without_enable(ctx.msg, module, ctx.command_first_word)
        return Continue()

    policy_mod = Module.assign(
        module_name="__policy_probe", alias=None, recommend_modules=None, developers=None, base=True
    )
    policy_mod._db_load = True
    fake_mm = SimpleNamespace(
        modules={module_name: module, "__policy_probe": policy_mod},
        parser_hook_subscriptions={
            HookPoint.COMMAND_BEFORE_PARSE: [
                build_subscription(
                    "__policy_probe",
                    HookMeta(function=policy_check, point=HookPoint.COMMAND_BEFORE_PARSE, name="policy"),
                    0,
                )
            ]
        },
    )
    fake_executor = ParserHookExecutor(fake_mm)

    session_info = SimpleNamespace(
        target_from="TEST",
        client_name="TEST",
        platform_from="TEST",
        platform_name="TEST",
        target_id="TEST|single-parse-target",
        sender_id="TEST|single-parse-user",
        sender_union_id=None,
        sender_union_info=object(),
        target_union_id=None,
        reply_id=None,
        message_id=None,
        tmp={},
        prefixes=["~"],
        messages=None,
        bot_name="Bot",
        muted=False,
        locale=Locale("zh_cn"),
        enabled_modules=[],
        require_enable_modules=False,
        typing_prompt_enabled=False,
        invalid_module_prompt_enabled=True,
        read_all_messages=True,
        use_running_mention=False,
        is_union_fresh=lambda: True,
        sync_derived_fields=lambda: None,
        refresh_info=AsyncMock(),
    )
    msg = SimpleNamespace(
        session_info=session_info,
        trigger_msg="",
        parsed_msg={},
        parsed_choices=[],
        sent=[],
        as_display=lambda text_only=False: f"~{module_name} b50 dx",
        send_message=AsyncMock(),
        start_typing=AsyncMock(),
        end_typing=AsyncMock(),
        release_execution_resources=AsyncMock(),
        check_super_user=lambda: False,
    )

    parse_calls = 0
    original_parse = CommandParser.parse

    def counted_parse(self, command):
        nonlocal parse_calls
        parse_calls += 1
        return original_parse(self, command)

    with (
        patch.object(CommandParser, "parse", counted_parse),
        patch.object(ModulesManager, "return_modules_list", return_value={module_name: module}),
        patch("akaribot.core.builtins.parser.message.get_parser_hook_executor", return_value=fake_executor),
        patch(
            "akaribot.core.builtins.parser.message.has_hook_subscribers",
            side_effect=fake_executor.has_subscribers,
        ),
        patch(
            "akaribot.core.builtins.parser.message.dispatch_parser_hook",
            side_effect=fake_executor.dispatch,
        ),
    ):
        await run_parser(msg)

    return captured == ["dx"] and parse_calls == 1


@func_case
async def test_parser_args(tester: Tester):
    """akaribot.core.builtins.parser 命令与参数解析测试"""
    await tester.test(_test_parse_template_choice, "parse_template 选项组测试")
    await tester.test(_test_parse_template_rejects_broken_choice, "parse_template 拒绝损坏的选项组")
    await tester.test(_test_parse_template_optional, "parse_template 可选参数测试")
    await tester.test(_test_parse_template_rejects_multi_character_short_option, "parse_template 拒绝多字符短选项")
    await tester.test(_test_parse_template_description, "parse_template 描述测试")
    await tester.test(_test_parse_template_variadic, "parse_template 可变长参数测试")
    await tester.test(_test_templates_to_str_with_desc, "templates_to_str 带描述测试")
    await tester.test(_test_templates_to_str_choice, "templates_to_str 选项组测试")
    await tester.test(_test_command_parser_required_choice, "命令必选其一解析测试")
    await tester.test(_test_command_parser_optional_choice, "命令可选其一解析测试")
    await tester.test(_test_command_parser_optional_choice_only_template, "仅包含可选选项的无参数命令解析测试")
    await tester.test(_test_default_command_help_doc, "默认命令帮助测试")
    await tester.test(_test_split_command_quotes, "命令分词引号测试")
    await tester.test(_test_split_command_option_quotes, "命令分词选项内联值引号测试")
    await tester.test(_test_command_parser_option_terminator, "命令选项终止符测试")
    await tester.test(_test_command_parser_option_inline_value, "命令选项内联值测试")
    await tester.test(_test_command_parser_option_missing_value, "命令选项缺少值测试")
    await tester.test(_test_command_parser_preserves_backslashes, "命令参数反斜杠保留测试")
    await tester.test(_test_command_parser_preserves_newlines, "命令参数换行保留测试")
    await tester.test(_test_command_parser_keeps_restricted_commands, "执行阶段解析保留受限命令测试")
    await tester.test(_test_error_detail_markdown_format, "Markdown 错误详情代码块测试")
    await tester.test(_test_resolve_parsed_value, "命令参数取值映射测试")
    await tester.test(_test_build_command_kwargs, "命令参数构建与选项注入测试")
    await tester.test(_test_command_allows_parallel, "命令并行声明判定测试")
    await tester.test(
        _test_command_parser_static_cache_and_dynamic_default_locale, "CommandParser 静态缓存与动态默认语言测试"
    )
    await tester.test(_test_single_message_parser_parses_command_once, "单条消息处理周期内命令仅解析 1 次测试")

    return tester
