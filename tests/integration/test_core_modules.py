"""akaribot.modules.core 核心模块集成测试。"""

from akaribot.testing import (
    func_case,
    Tester,
    All,
    Contains,
    ContainsAll,
    Match,
    Not,
)
from akaribot.modules.core.common_tools.help import regex_disable_prefixes


@func_case
async def test_version(tester: Tester):
    """version 命令测试。"""
    await tester.integrate("~version", Contains("版本"), "version 应输出版本信息")

    return tester


@func_case
async def test_about(tester: Tester):
    """about 命令测试。"""
    await tester.integrate("~about", Contains("AGPL-3.0"), "about 应显示关于信息")

    return tester


@func_case
async def test_help(tester: Tester):
    """help 命令测试。"""
    await tester.integrate("~help", Contains("基础模块"), "help 应显示基础模块列表")
    await tester.integrate("~help help", Contains("--img"), "help 帮助应展示强制图片选项")
    await tester.integrate("~help version", ContainsAll("version", "版本号"), "help version 应显示版本帮助与描述")
    await tester.integrate(
        "~help url-audit",
        ContainsAll("~url-audit allowlist", "~url-audit blocklist"),
        "url-audit 帮助应展示允许列表与阻止列表子命令",
    )
    await tester.integrate(
        "~help mojang-status",
        ContainsAll("~mojang-status", "在线模块文档"),
        "help 应展示仅注册默认命令的模块用法与在线文档链接",
    )
    await tester.integrate(
        "~help bilibili",
        ContainsAll("提示：", regex_disable_prefixes[0]),
        "包含正则规则的详细 help 应展示当前配置的临时停用前缀",
    )
    await tester.integrate(
        "~help arcaea-rss",
        Contains("目标模块可能不存在"),
        "不支持推送能力的会话查看订阅扩展模块帮助时应提示模块不存在",
    )
    await tester.integrate(
        "~help arc-rss",
        Contains("目标模块可能不存在"),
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
    await tester.integrate("~about version", Contains("版本"), "about version 应输出版本信息")
    await tester.integrate(
        "~about ping",
        All(Contains("Pong!"), Not(Contains("WebRender")), Not(Contains("JobQueue"))),
        "about ping 应仅输出 Pong! 而非服务器详细状态",
    )
    await tester.integrate(
        "~about status",
        ContainsAll("WebRender", "JobQueue", "Python"),
        "about status 应输出包含 WebRender、JobQueue 与 Python 的详细状态信息",
    )
    await tester.integrate(
        "~status",
        ContainsAll("WebRender", "JobQueue"),
        "status 别名应指向 about status",
    )
    await tester.integrate("~bind whoami", Contains("用户组"), "bind whoami 应显示用户组信息")

    return tester


@func_case
async def test_merged_setup_commands(tester: Tester):
    """setup 前缀、语言与别名子命令测试。"""
    await tester.integrate(
        "~help setup",
        ContainsAll("~setup prefix", "~setup locale", "~setup alias"),
        "setup 帮助应展示前缀、语言与别名子命令",
    )
    await tester.integrate("~setup prefix list", Contains("前缀"), "setup prefix list 应显示前缀")
    await tester.integrate("~setup locale", Contains("简体中文"), "setup locale 应显示语言列表")
    await tester.integrate("~setup alias list", Contains("别名"), "setup alias list 应显示别名列表")
    await tester.integrate(
        "~setup list", ContainsAll("场景设置", "用户设置"), "setup list 应同时列出场景设置与用户设置"
    )
    await tester.integrate(
        "~setup list target",
        All(Contains("场景设置"), Contains("时间偏移"), Not(Contains("用户设置"))),
        "setup list target 应仅列出场景设置",
    )
    await tester.integrate(
        "~setup list sender",
        All(Contains("用户设置"), Contains("输入提示"), Not(Contains("场景设置"))),
        "setup list sender 应仅列出用户设置",
    )
    await tester.integrate("~setup dark true", Contains("已启用深色模式"), "setup dark true 应启用深色模式")
    await tester.integrate("~setup dark false", Contains("已停用深色模式"), "setup dark false 应停用深色模式")
    await tester.integrate("~setup timeoffset +5:30", Contains("UTC+5:30"), "场景时区应支持半小时偏移")
    await tester.integrate("~setup timeoffset reset", Contains("默认"), "场景时区应能恢复默认值")
    await tester.integrate("~setup timezone +3", Contains("UTC+3"), "用户显示时区应能单独设置")
    await tester.integrate("~setup timezone reset", Contains("跟随"), "用户显示时区应能恢复跟随场景")

    return tester


@func_case
async def test_setup_cooldown_commands(tester: Tester):
    """setup cooldown 的命令级冷却设置测试。"""
    await tester.integrate(
        "~setup cooldown 30 -m wordle",
        ContainsAll("wordle", "30"),
        "setup cooldown -m 应单独设置指定模块的命令冷却时间",
    )
    await tester.integrate(
        "~setup list target",
        Contains("1 个模块被单独设置"),
        "设置面板应提示单独设置的模块数量",
    )
    await tester.integrate(
        "~setup cooldown reset -m wordle",
        Contains("已重置模块 wordle 的命令冷却时间"),
        "setup cooldown reset -m 应重置指定模块的命令冷却时间",
    )
    await tester.integrate(
        "~setup cooldown off -m wordle",
        Contains("已停用模块 wordle 的命令冷却时间"),
        "setup cooldown off -m 应停用指定模块的命令冷却",
    )
    await tester.integrate(
        "~setup cooldown reset",
        Contains("已重置全部模块的命令冷却时间"),
        "setup cooldown reset 应重置全部模块的命令冷却",
    )
    await tester.integrate(
        "~setup list target",
        Not(Contains("单独设置")),
        "清除全部单独冷却后设置面板应移除单独设置提示",
    )
    await tester.integrate(
        "~setup cooldown off",
        Contains("已停用"),
        "setup cooldown off 应停用全局命令冷却",
    )
    await tester.integrate(
        "~setup cooldown",
        Contains("语法错误"),
        "setup cooldown 缺少参数时应提示语法错误",
    )
    await tester.integrate(
        "~setup cooldown 0 -m wordle",
        Contains("已停用模块 wordle 的命令冷却时间"),
        "setup cooldown 0 -m 应按停用冷却处理",
    )
    await tester.integrate(
        "~setup cooldown 30 -m no_such_module_xyz",
        Contains("未找到"),
        "setup cooldown -m 对不存在的模块应返回未找到模块的提示",
    )

    return tester


@func_case
async def test_module_list(tester: Tester):
    """module list 命令测试。"""
    await tester.integrate("~module list", Contains("当前可用模块列表"), "module list 应显示模块列表")

    return tester


@func_case
async def test_module_enable_disable(tester: Tester):
    """module enable 与 disable 命令测试。"""
    await tester.integrate("~module disable coin", Contains("已停用模块"), "module disable 应提示已停用")
    await tester.integrate("~module enable coin", Contains("成功"), "module enable 应提示成功")
    await tester.integrate("~module enable version", Contains("已处于启用状态"), "module enable 已启用模块应提示已启用")
    await tester.integrate(
        "~module disable version", Contains("基础模块"), "module disable 基础模块时应提示该模块为基础模块"
    )
    await tester.integrate(
        "~module enable nonexistent_xyz", Contains("不存在"), "module enable 不存在的模块应提示不存在"
    )

    return tester


@func_case
async def test_alias(tester: Tester):
    """alias 命令测试。"""
    await tester.integrate("~alias list", Contains("别名"), "alias list 应显示别名列表")
    await tester.integrate("~alias add test_alias version", Contains("别名"), "alias add 应返回别名提示")
    await tester.integrate("~alias remove test_alias", Contains("不存在"), "alias remove 不存在的别名应提示不存在")
    await tester.integrate("~alias reset", Contains("重置"), "alias reset 应提示重置")

    return tester


@func_case
async def test_prefix(tester: Tester):
    """prefix 命令测试。"""
    await tester.integrate("~prefix list", Contains("前缀"), "prefix list 应显示前缀")
    await tester.integrate("~prefix add !", Contains("已添加"), "prefix add 应提示已添加")
    await tester.integrate("~prefix list", Contains("!"), "prefix list 应包含新前缀")
    await tester.integrate("~prefix remove !", Contains("已移除"), "prefix remove 应提示已移除")
    await tester.integrate("~prefix reset", Contains("已重置"), "prefix reset 应提示已重置")

    return tester


@func_case
async def test_unknown_command(tester: Tester):
    """未知命令测试。"""
    await tester.integrate(
        "~this_command_does_notexist_xyz_12345",
        Contains("此模块不存在"),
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
        ContainsAll("ID", "TEST|0", "用户组", "场景组", "TEST|Console|0"),
        "whoami 应显示用户 ID、所属用户组与场景组及组内已绑定的场景",
    )

    return tester


@func_case
async def test_locale(tester: Tester):
    """locale 命令测试。"""
    await tester.integrate("~locale", ContainsAll("支持的语言列表", "简体中文"), "locale 应显示语言列表")
    await tester.integrate("~locale en_us", Contains("Success"), "locale 切换为英文后应返回英文提示")
    await tester.integrate("~locale zh_cn", Contains("成功"), "locale 恢复为中文后应返回中文提示")

    return tester


@func_case
async def test_petal(tester: Tester):
    """petal 命令测试。"""
    await tester.integrate("~petal", Contains("花瓣"), "petal 应显示花瓣信息")
    await tester.integrate("~petal sign", Contains("签到"), "petal sign 应提示签到结果")

    return tester


@func_case
async def test_say(tester: Tester):
    """say 命令测试。"""
    await tester.integrate(r"~say a\b", Match(r"a\b"), "say 应原样输出单个反斜杠")
    await tester.integrate(r"~say a\\b", Match(r"a\\b"), "say 应原样输出连续 2 个反斜杠")
    await tester.integrate(r"~say \d+", Match(r"\d+"), "say 应原样输出正则表达式中的反斜杠")
    await tester.integrate("~say TEST|0 hi", Match("<AT:TEST|0> hi"), "say 应将发送者 ID 转换为 AT 码")

    return tester
