"""akaribot.modules.core 核心模块集成测试。"""

from akaribot.core.constants.path import cache_path
from akaribot.core.i18n import Locale
from akaribot.modules.core.common_tools.help import regex_disable_prefixes
from akaribot.testing import (
    All,
    Contains,
    ContainsAll,
    HasI18N,
    Match,
    Not,
    Predicate,
    Tester,
    func_case,
)
from akaribot.testing.mock.scheduler import force_run_schedule, strict_http


@func_case
async def test_version(tester: Tester):
    """version 命令测试。"""
    await tester.integrate(
        "~version",
        HasI18N("core.message.about.version") | HasI18N("core.message.about.version.unknown"),
        "version 应输出版本信息",
    )

    return tester


@func_case
async def test_about(tester: Tester):
    """about 命令测试。"""
    await tester.integrate(
        "~about",
        HasI18N("core.message.about.introduction") & Contains("AGPL-3.0"),
        "about 应显示关于信息",
    )

    return tester


@func_case
async def test_help(tester: Tester):
    """help 命令测试。"""
    await tester.integrate("~help", HasI18N("core.message.help.legacy.base"), "help 应显示基础模块列表")
    await tester.integrate("~help help", Contains("--img"), "help 帮助应展示强制图片选项")
    await tester.integrate(
        "~help version",
        Contains("version") & HasI18N("core.help.about.version"),
        "help version 应显示版本帮助与描述",
    )
    await tester.integrate(
        "~help url-audit",
        ContainsAll("~url-audit allowlist", "~url-audit blocklist"),
        "url-audit 帮助应展示允许列表与阻止列表子命令",
    )
    await tester.integrate(
        "~help mojang-status",
        Contains("~mojang-status") & HasI18N("core.message.help.helpdoc.address"),
        "help 应展示仅注册默认命令的模块用法与在线文档链接",
    )
    await tester.integrate(
        "~help bilibili",
        HasI18N("core.help.regex.disable_tip", prefixes=regex_disable_prefixes[0]),
        "包含正则规则的详细 help 应展示当前配置的临时停用前缀",
    )
    await tester.integrate(
        "~help arcaea-rss",
        HasI18N("core.message.help.not_found"),
        "不支持推送能力的会话查看订阅扩展模块帮助时应提示模块不存在",
    )
    await tester.integrate(
        "~help arc-rss",
        HasI18N("core.message.help.not_found"),
        "订阅扩展模块的别名同样应按模块不存在处理",
    )

    return tester


@func_case
async def test_merged_about_bind_commands(tester: Tester):
    """about 与 bind 信息类子命令测试。"""
    await tester.integrate(
        "~help about",
        ContainsAll("~about version", "~about ping", "~about status"),
        "about 帮助应展示版本、状态与详细状态子命令",
    )
    await tester.integrate(
        "~help bind",
        Contains("~bind whoami"),
        "bind 帮助应展示 whoami 子命令",
    )
    await tester.integrate(
        "~about version",
        HasI18N("core.message.about.version") | HasI18N("core.message.about.version.unknown"),
        "about version 应输出版本信息",
    )
    await tester.integrate(
        "~about ping",
        All(
            Contains("Pong!"),
            HasI18N("core.message.about.ping"),
            Not(Contains("WebRender")),
            Not(Contains("JobQueue")),
        ),
        "about ping 应仅输出 Pong! 而非服务器详细状态",
    )
    await tester.integrate(
        "~about status",
        HasI18N("core.message.about.status.detail") & ContainsAll("WebRender", "JobQueue", "Python"),
        "about status 应输出包含 WebRender、JobQueue 与 Python 的详细状态信息",
    )
    await tester.integrate(
        "~status",
        HasI18N("core.message.about.status.detail") & ContainsAll("WebRender", "JobQueue"),
        "status 别名应指向 about status",
    )
    await tester.integrate(
        "~bind whoami",
        HasI18N("core.message.bind.whoami.sender.union"),
        "bind whoami 应显示用户组信息",
    )

    return tester


@func_case
async def test_merged_setup_commands(tester: Tester):
    """setup 前缀、语言与别名子命令测试。"""
    await tester.integrate(
        "~help setup",
        ContainsAll("~setup prefix", "~setup locale", "~setup alias"),
        "setup 帮助应展示前缀、语言与别名子命令",
    )
    await tester.integrate(
        "~setup prefix list",
        HasI18N("core.message.setup.prefix.list.default"),
        "setup prefix list 应显示前缀",
    )
    await tester.integrate(
        "~setup locale",
        HasI18N("core.message.setup.locale.langlist", langlist=HasI18N("language")),
        "setup locale 应显示语言列表",
    )
    await tester.integrate(
        "~setup alias list",
        HasI18N("core.message.alias.list.none"),
        "setup alias list 应显示别名列表",
    )
    await tester.integrate(
        "~setup list",
        HasI18N("core.message.setup.list.target") & HasI18N("core.message.setup.list.sender"),
        "setup list 应同时列出场景设置与用户设置",
    )
    await tester.integrate(
        "~setup list target",
        All(
            HasI18N("core.message.setup.list.target"),
            HasI18N("core.message.setup.list.item.timeoffset"),
            Not(HasI18N("core.message.setup.list.sender")),
        ),
        "setup list target 应仅列出场景设置",
    )
    await tester.integrate(
        "~setup list sender",
        All(
            HasI18N("core.message.setup.list.sender"),
            HasI18N("core.message.setup.list.item.typing"),
            Not(HasI18N("core.message.setup.list.target")),
        ),
        "setup list sender 应仅列出用户设置",
    )
    await tester.integrate(
        "~setup dark true", HasI18N("core.message.setup.dark.enable"), "setup dark true 应启用深色模式"
    )
    await tester.integrate(
        "~setup dark false",
        HasI18N("core.message.setup.dark.disable"),
        "setup dark false 应停用深色模式",
    )
    await tester.integrate(
        "~setup timeoffset +5:30",
        HasI18N("core.message.setup.timeoffset.success", offset="+5:30") & Contains("UTC+5:30"),
        "场景时区应支持半小时偏移",
    )
    await tester.integrate(
        "~setup timeoffset reset",
        HasI18N("core.message.setup.timeoffset.reset"),
        "场景时区应能恢复默认值",
    )
    await tester.integrate(
        "~setup timezone +3",
        HasI18N("core.message.setup.timezone.success", offset="+3") & Contains("UTC+3"),
        "用户显示时区应能单独设置",
    )
    await tester.integrate(
        "~setup timezone reset",
        HasI18N("core.message.setup.timezone.reset"),
        "用户显示时区应能恢复跟随场景",
    )

    return tester


@func_case
async def test_setup_cooldown_commands(tester: Tester):
    """setup cooldown 的命令级冷却设置测试。"""
    await tester.integrate(
        "~setup cooldown 30 -m wordle",
        HasI18N("core.message.setup.cooldown.command.success", module="wordle", time=30),
        "setup cooldown -m 应单独设置指定模块的命令冷却时间",
    )
    await tester.integrate(
        "~setup list target",
        HasI18N("core.message.setup.list.value.cooldown.overrides", count=1),
        "设置面板应提示单独设置的模块数量",
    )
    await tester.integrate(
        "~setup cooldown reset -m wordle",
        HasI18N("core.message.setup.cooldown.command.reset", module="wordle"),
        "setup cooldown reset -m 应重置指定模块的命令冷却时间",
    )
    await tester.integrate(
        "~setup cooldown off -m wordle",
        HasI18N("core.message.setup.cooldown.command.disable", module="wordle"),
        "setup cooldown off -m 应停用指定模块的命令冷却",
    )
    await tester.integrate(
        "~setup cooldown reset",
        HasI18N("core.message.setup.cooldown.command.reset_all"),
        "setup cooldown reset 应重置全部模块的命令冷却",
    )
    await tester.integrate(
        "~setup list target",
        HasI18N("core.message.setup.list.target")
        & Not(HasI18N("core.message.setup.list.value.cooldown.overrides", count=1)),
        "清除全部单独冷却后设置面板应移除单独设置提示",
    )
    await tester.integrate(
        "~setup cooldown off",
        HasI18N("core.message.setup.cooldown.off"),
        "setup cooldown off 应停用全局命令冷却",
    )
    await tester.integrate(
        "~setup cooldown",
        HasI18N("parser.command.invalid.syntax"),
        "setup cooldown 缺少参数时应提示语法错误",
    )
    await tester.integrate(
        "~setup cooldown 0 -m wordle",
        HasI18N("core.message.setup.cooldown.command.disable", module="wordle"),
        "setup cooldown 0 -m 应按停用冷却处理",
    )
    await tester.integrate(
        "~setup cooldown 30 -m no_such_module_xyz",
        HasI18N("core.message.setup.cooldown.command.not_found", module="no_such_module_xyz"),
        "setup cooldown -m 对不存在的模块应返回未找到模块的提示",
    )

    return tester


@func_case
async def test_module_list(tester: Tester):
    """module list 命令测试。"""
    await tester.integrate("~module list", HasI18N("core.message.help.legacy.availables"), "module list 应显示模块列表")

    return tester


@func_case
async def test_module_enable_disable(tester: Tester):
    """module enable 与 disable 命令测试。"""
    await tester.integrate(
        "~module disable coin",
        HasI18N("core.message.module.disable.success", module="coin"),
        "module disable 应提示已停用",
    )
    await tester.integrate(
        "~module enable coin",
        HasI18N("core.message.module.enable.success", module="coin"),
        "module enable 应提示成功",
    )
    await tester.integrate(
        "~module enable version",
        HasI18N("core.message.module.enable.already", module="about"),
        "module enable 已启用模块应提示已启用",
    )
    await tester.integrate(
        "~module disable version",
        HasI18N("core.message.module.disable.base", module="about"),
        "module disable 基础模块时应提示该模块为基础模块",
    )
    await tester.integrate(
        "~module enable nonexistent_xyz",
        HasI18N("core.message.module.enable.not_found", module="nonexistent_xyz"),
        "module enable 不存在的模块应提示不存在",
    )

    return tester


@func_case
async def test_alias(tester: Tester):
    """alias 命令测试。"""
    await tester.integrate("~alias list", HasI18N("core.message.alias.list.none"), "alias list 应显示别名列表")
    await tester.integrate(
        "~alias add test_alias version",
        HasI18N("core.message.alias.add.invalid_prefix"),
        "alias add 缺少前缀时应提示命令必须以命令前缀开头",
    )
    await tester.integrate(
        "~alias remove test_alias",
        HasI18N("core.message.alias.not_found", alias="test alias"),
        "alias remove 不存在的别名应提示不存在",
    )
    await tester.integrate("~alias reset", HasI18N("core.message.alias.reset.success"), "alias reset 应提示重置")

    return tester


@func_case
async def test_prefix(tester: Tester):
    """prefix 命令测试。"""
    await tester.integrate("~prefix list", HasI18N("core.message.setup.prefix.list.default"), "prefix list 应显示前缀")
    await tester.integrate(
        "~prefix add !",
        HasI18N("core.message.setup.prefix.add.success", prefix="!"),
        "prefix add 应提示已添加",
    )
    await tester.integrate(
        "~prefix list",
        HasI18N("core.message.setup.prefix.list.custom", prefixes="!") & Contains("!"),
        "prefix list 应包含新前缀",
    )
    await tester.integrate(
        "~prefix remove !",
        HasI18N("core.message.setup.prefix.remove.success", prefix="!"),
        "prefix remove 应提示已移除",
    )
    await tester.integrate("~prefix reset", HasI18N("core.message.setup.prefix.reset"), "prefix reset 应提示已重置")

    return tester


@func_case
async def test_unknown_command(tester: Tester):
    """未知命令测试。"""
    await tester.integrate(
        "~this_command_does_notexist_xyz_12345",
        HasI18N("parser.command.invalid.module"),
        "未知命令应提示模块不存在",
    )

    return tester


@func_case
async def test_ping(tester: Tester):
    """ping 命令测试。"""
    await tester.integrate(
        "~ping",
        All(
            Contains("Pong!"),
            HasI18N("core.message.about.ping"),
            Not(HasI18N("core.message.about.status.detail")),
            Not(Contains("WebRender")),
            Not(Contains("JobQueue")),
            Not(Contains("Python")),
        ),
        "ping 应仅输出 Pong! 而非服务器详细状态",
    )

    return tester


@func_case
async def test_whoami(tester: Tester):
    """whoami 命令测试。"""
    await tester.integrate(
        "~whoami",
        All(
            HasI18N("core.message.bind.whoami.sender", id="TEST|0"),
            HasI18N("core.message.bind.whoami.target", id="TEST|Console|0"),
            HasI18N("core.message.bind.whoami.sender.union"),
            HasI18N("core.message.bind.whoami.target.union"),
            ContainsAll("TEST|0", "TEST|Console|0"),
        ),
        "whoami 应显示用户 ID、所属用户组与场景组及组内已绑定的场景",
    )

    return tester


@func_case
async def test_locale(tester: Tester):
    """locale 命令测试。"""
    await tester.integrate(
        "~locale",
        HasI18N("core.message.setup.locale.langlist", langlist=HasI18N("language")),
        "locale 应显示语言列表",
    )
    await tester.integrate(
        "~locale en_us",
        Contains(Locale("en_us").t("message.success")),
        "locale 切换为英文后应返回英文提示",
    )
    await tester.integrate(
        "~locale zh_cn",
        Contains(Locale("zh_cn").t("message.success"))
        & Predicate(lambda r: r["session_info"].locale.locale == "en_us"),
        "locale 恢复为中文前会话应保持英文环境并返回中文提示",
    )
    await tester.integrate(
        "~ping",
        HasI18N("core.message.about.ping") & Predicate(lambda r: r["session_info"].locale.locale == "zh_cn"),
        "locale 恢复为中文后后续会话应使用中文环境",
    )

    return tester


@func_case
async def test_petal(tester: Tester):
    """petal 命令测试。"""
    await tester.integrate("~petal", HasI18N("core.message.petal.self"), "petal 应显示花瓣信息")
    await tester.integrate(
        "~petal sign",
        (HasI18N("core.message.petal.sign.success") & HasI18N("petal.message.gained.success"))
        | HasI18N("core.message.petal.sign.already"),
        "petal sign 应提示签到结果",
    )

    return tester


@func_case
async def test_say(tester: Tester):
    """say 命令测试。"""
    await tester.integrate(r"~say a\b", Match(r"a\b"), "say 应原样输出单个反斜杠")
    await tester.integrate(r"~say a\\b", Match(r"a\\b"), "say 应原样输出连续 2 个反斜杠")
    await tester.integrate(r"~say \d+", Match(r"\d+"), "say 应原样输出正则表达式中的反斜杠")
    await tester.integrate("~say TEST|0 hi", Match("<AT:TEST|0> hi"), "say 应将发送者 ID 转换为 AT 码")

    return tester


async def _test_purge_recreates_cache_dir():
    cache_path.mkdir(parents=True, exist_ok=True)
    probe = cache_path / "purge_probe.tmp"
    probe.write_text("stale", encoding="utf-8")

    with strict_http():
        results = await force_run_schedule("purge", timeout=25)

    # 目录需要保留（后续写入缓存依赖该目录存在），但其中的残留文件应当清除。
    return bool(results) and all(r["success"] for r in results) and cache_path.exists() and not probe.exists()


@func_case
async def test_purge_recreates_cache_dir(tester: Tester):
    """purge 定时任务测试。"""
    await tester.test(_test_purge_recreates_cache_dir, "purge 重建缓存目录测试")
    return tester
