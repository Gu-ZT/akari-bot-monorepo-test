from akari_bot_i18n.i18n import (
    Locale,
    audit_terms,
    build_locale_snapshot,
    connect_locale_snapshot,
    derive_term_candidates,
    get_available_locales,
    safe_strftime,
)

__all__ = [
    "Locale",
    "audit_terms",
    "build_locale_snapshot",
    "collect_locale_paths",
    "connect_locale_snapshot",
    "derive_term_candidates",
    "get_available_locales",
    "safe_strftime",
]


def collect_locale_paths() -> list[str]:
    """收集全部 locale 目录。

    通过发现层获取路径，确保以 wheel 安装后仍能定位各成员包的 locale 目录，
    避免按源码相对路径扫描返回空列表而使文案回退为键名。

    :return: locale 目录路径列表，核心包的目录排列在前。
    """
    from akaribot.core.registry import PackageRegistry

    return PackageRegistry.locales_paths()
