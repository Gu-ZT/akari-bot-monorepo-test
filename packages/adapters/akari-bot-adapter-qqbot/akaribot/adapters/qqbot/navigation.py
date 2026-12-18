from functools import lru_cache
import json
from pathlib import Path

from botpy.configuration import Menu, Panel

from akaribot.core.api import BaseConfig, Locale

PANEL_SCOPES = ("c2c", "group", "channel", "dm")
_LOCALES_DIR = Path(__file__).parent / "locales"


# C2C 输入框上方菜单最多 10 组，按钮名称最多 10 个字符（5 个汉字）。
# 子菜单最多 5 个命令，命令名称最多 14 个字符（7 个汉字）。

MENU_GROUPS = (
    (
        "qqbot.navigation.menu.start",
        (
            ("qqbot.navigation.menu.start.help", "help"),
            ("qqbot.navigation.menu.start.ping", "ping"),
            ("qqbot.navigation.menu.start.about", "about"),
        ),
    ),
    (
        "qqbot.navigation.menu.settings",
        (
            ("qqbot.navigation.menu.settings.sender", "setup list sender"),
            ("qqbot.navigation.menu.settings.target", "setup list target"),
        ),
    ),
    (
        "qqbot.navigation.menu.account",
        (
            ("qqbot.navigation.menu.account.whoami", "whoami"),
            ("qqbot.navigation.menu.account.locale", "locale"),
            ("qqbot.navigation.menu.account.bind", "bind self"),
        ),
    ),
)

# 斜杠命令面板支持 20 个命令槽位，命令名称最多 14 个字符（7 个汉字），简介最多 30 个字符（15 个汉字）。
PANEL_COMMANDS = (
    ("help", "qqbot.navigation.panel.help"),
    ("ping", "qqbot.navigation.panel.ping"),
    ("whoami", "qqbot.navigation.panel.whoami"),
    ("bugtracker", "qqbot.navigation.panel.bugtracker"),
    ("color", "qqbot.navigation.panel.color"),
    ("wiki", "qqbot.navigation.panel.wiki"),
    ("mcserver", "qqbot.navigation.panel.mcserver"),
    ("mcplayer", "qqbot.navigation.panel.mcplayer"),
    ("nintendo-err", "qqbot.navigation.panel.nintendo_err"),
    ("maimai", "qqbot.navigation.panel.maimai"),
    ("chunithm", "qqbot.navigation.panel.chunithm"),
    ("cytoid", "qqbot.navigation.panel.cytoid"),
    ("24", "qqbot.navigation.panel.twenty_four"),
    ("cc", "qqbot.navigation.panel.cc"),
    ("coin", "qqbot.navigation.panel.coin"),
    ("dice", "qqbot.navigation.panel.dice"),
    ("wordle", "qqbot.navigation.panel.wordle"),
    ("emojimix", "qqbot.navigation.panel.emojimix"),
    ("phigros", "qqbot.navigation.panel.phigros"),
    ("hitokoto", "qqbot.navigation.panel.hitokoto"),
)

PANEL_GROUPS = (("base", PANEL_COMMANDS),)


@lru_cache(maxsize=8)
def _load_locale_file(language: str) -> dict[str, str]:
    path = _LOCALES_DIR / f"{language}.json"
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def _resolve_text(locale: Locale, key: str) -> str:
    if key in locale:
        return locale.t(key, locale_failed_prompt=False)
    # 若适配器导入阶段尚未连接全局语言快照，则直接读取包内本地化文件。
    for language in (locale.locale, *locale.fallback_lng, "zh_cn"):
        bundle = _load_locale_file(language)
        if key in bundle:
            return bundle[key]
    return locale.t(key, locale_failed_prompt=False)


def build_navigation(locale: Locale | None = None) -> tuple[Menu, tuple[Panel, ...]]:
    """构造 QQ 平台的静态全局菜单与命令面板。

    :param locale: 用于解析菜单名称与命令简介的语言对象，未传入时使用默认语言。
    :return: 由静态菜单与各场景命令面板组成的二元组。
    """
    resolved_locale = locale or Locale(BaseConfig.default_locale)
    menu = Menu(
        items=[
            Menu.submenu(
                _resolve_text(resolved_locale, group_key),
                [
                    Menu.sub.message(_resolve_text(resolved_locale, item_key), f"/{command}")
                    for item_key, command in items
                ],
            )
            for group_key, items in MENU_GROUPS
        ]
    )
    panels = tuple(
        Panel(
            f"akari-static-{scope}" + (f"-{group_key}" if group_key else ""),
            scope=scope,
            items=[
                Panel.command(command, desc=_resolve_text(resolved_locale, desc_key)) for command, desc_key in commands
            ],
        )
        for scope in PANEL_SCOPES
        for group_key, commands in PANEL_GROUPS
    )
    return menu, panels


__all__ = [
    "MENU_GROUPS",
    "PANEL_COMMANDS",
    "PANEL_GROUPS",
    "PANEL_SCOPES",
    "build_navigation",
]
