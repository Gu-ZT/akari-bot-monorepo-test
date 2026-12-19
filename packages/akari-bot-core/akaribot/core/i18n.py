from __future__ import annotations

import os
import sys
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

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
    "ensure_core_locale",
    "get_available_locales",
    "get_core_locale",
    "resolve_core_locale",
    "safe_strftime",
    "t_core",
]

# 与 `akaribot.core.constants.default.lang_list` 保持一致，直接声明常量以避免在入口阶段触发路径常量初始化。
_CORE_LOCALES_DIR = Path(__file__).resolve().parent / "locales"
_CORE_SUPPORTED_LOCALES = ("zh_cn", "zh_tw", "en_us", "ja_jp", "ko_kr")
_CORE_DEFAULT_LOCALE = "zh_cn"
_CORE_SNAPSHOT_NAMESPACE = "akari-bot-core"


def collect_locale_paths() -> list[str]:
    """收集全部 locale 目录。

    通过发现层获取路径，确保以 wheel 安装后仍能定位各成员包的 locale 目录，避免按源码相对路径扫描返回空列表而使文案回退为键名。

    :return: locale 目录路径列表，核心包的目录排列在前。
    """
    from akaribot.core.registry import PackageRegistry

    return PackageRegistry.locales_paths()


def _normalize_locale(value: str | None) -> str:
    if not value:
        return _CORE_DEFAULT_LOCALE
    text = value.split(".")[0].split("@")[0].replace("-", "_").strip()
    lowered = text.lower()
    if lowered in _CORE_SUPPORTED_LOCALES:
        return lowered
    primary = lowered.split("_", 1)[0]
    for code in _CORE_SUPPORTED_LOCALES:
        if primary == code.split("_", 1)[0]:
            return code
    return _CORE_DEFAULT_LOCALE


def _instance_default_locale() -> str | None:
    cfg_mod = sys.modules.get("akaribot.core.builtins.config")
    cfg_manager = getattr(cfg_mod, "CFGManager", None)
    if cfg_manager is not None:
        try:
            document = cfg_manager.document("config")
            if isinstance(document, Mapping) and document.get("default_locale"):
                return str(document["default_locale"])
        except Exception:  # noqa: BLE001 - 内存配置读取失败时回退至文件读取。
            pass
    config_dir = os.environ.get("AKARI_CONFIG_PATH")
    if config_dir:
        config_file = Path(config_dir).expanduser() / "config.toml"
    else:
        instance_dir = Path(os.environ.get("AKARI_INSTANCE_DIR") or ".").expanduser()
        config_file = instance_dir / "config" / "config.toml"
    if not config_file.is_file():
        return None
    try:
        data = tomllib.loads(config_file.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - 配置文件损坏时回退至默认语言，避免阻断诊断输出。
        return None
    value = data.get("default_locale") if isinstance(data, Mapping) else None
    return str(value) if value else None


def resolve_core_locale(explicit: str | None = None) -> str:
    """解析核心入口与工具函数使用的语言代码。

    优先级依次为调用方传入的参数、环境变量 ``AKARIBOT_LANG``、实例配置 ``default_locale`` 与默认语言。

    :param explicit: 调用方指定的语言代码。
    :return: 规范化后的语言代码。
    """
    for candidate in (explicit, os.environ.get("AKARIBOT_LANG"), _instance_default_locale()):
        if candidate:
            return _normalize_locale(candidate)
    return _CORE_DEFAULT_LOCALE


def ensure_core_locale() -> None:
    """确保当前进程已连接包含核心文案的语言快照。"""
    if get_available_locales() and "bot_name" in Locale(_CORE_DEFAULT_LOCALE, term_candidates=None):
        return
    build_locale_snapshot(
        list(_CORE_SUPPORTED_LOCALES),
        [str(_CORE_LOCALES_DIR)],
        _CORE_SNAPSHOT_NAMESPACE,
        audit_terms=False,
    )
    connect_locale_snapshot(_CORE_SNAPSHOT_NAMESPACE)


def get_core_locale(locale: str | None = None) -> Locale:
    """获取已连接核心语言快照的 :class:`Locale` 实例。

    :param locale: 语言代码，省略时按 :func:`resolve_core_locale` 解析。
    :return: 可直接用于翻译的 :class:`Locale` 实例。
    """
    ensure_core_locale()
    return Locale(resolve_core_locale(locale), term_candidates=None)


def t_core(key: str, *, locale: str | None = None, **kwargs: Any) -> str:
    """翻译核心文案键。

    :param key: 文案键名。
    :param locale: 语言代码，省略时按 :func:`resolve_core_locale` 解析。
    :param kwargs: 模板插值参数。
    :return: 翻译后的字符串。
    """
    return get_core_locale(locale).t(key, locale_failed_prompt=False, **kwargs)
