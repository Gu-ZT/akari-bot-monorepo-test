"""CLI 与 TUI 的本地化。

直接使用 PyPI 上的 ``akari-bot-i18n`` 实现本地化。``zh_cn`` 为仓库中唯一手动维护的语言文件，
其余语言交由 Weblate 翻译，缺失键时按回退顺序查找。
语言文件作为包内资源，通过 ``importlib.resources`` 定位，打包或 wheel 安装后均可正常读取。
"""

from __future__ import annotations

import os
import sys
from importlib.resources import files
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    Locale: type[Any]

# 与 core 的 lang_list 保持一致，新增语言时同步更新。
SUPPORTED_LOCALES = ("zh_cn", "zh_tw", "en_us", "ja_jp", "ko_kr")
DEFAULT_LOCALE = "zh_cn"
# 缺少对应键时按英文、中文的顺序回退。
FALLBACK_LOCALES = ("en_us", "zh_cn")

LOCALE_ENV = "AKARIBOT_LANG"
_NAMESPACE = "akaribot-cli"

_loaded_locales: set[str] = set()
_connected_namespace: str | None = None
_cache: dict[str, Any] = {}


def _backend() -> Any:
    # 延迟导入底层 i18n 包，避免 `--version` 等无文案调用加载 sqlite3 与快照模块。
    from akari_bot_i18n import i18n as backend

    return backend


def build_locale_snapshot(
    lang_list: list[str],
    locales_path: list[str],
    namespace: str,
    *,
    audit_terms: bool = True,
) -> list[str]:
    """构建并发布命名语言快照。

    :param lang_list: 需要收录的语言代码列表。
    :param locales_path: 语言文件目录列表。
    :param namespace: 快照命名空间。
    :param audit_terms: 是否在构建阶段校验术语引用。
    :return: 构建阶段发现的错误列表。
    """
    return _backend().build_locale_snapshot(lang_list, locales_path, namespace, audit_terms=audit_terms)


def connect_locale_snapshot(namespace: str) -> str:
    """连接已发布的命名语言快照并同步当前进程的已加载语言集合。

    :param namespace: 快照命名空间。
    :return: 快照代数标识。
    """
    global _loaded_locales, _connected_namespace
    backend = _backend()
    generation = backend.connect_locale_snapshot(namespace)
    _loaded_locales = set(backend.get_available_locales()) or set(SUPPORTED_LOCALES)
    _connected_namespace = namespace
    _cache.clear()
    return generation


def __getattr__(name: str) -> Any:
    if name == "Locale":
        return _backend().Locale
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def locales_dir() -> str:
    """返回语言文件所在目录。

    :return: 目录路径字符串。
    """
    return str(files("akaribot.cli").joinpath("locales"))


def normalize(value: str | None) -> str:
    """将语言标识规范化为受支持的语言代码。

    接受 ``zh-CN``、``zh_CN.UTF-8``、``en`` 等系统 locale 写法。

    :param value: 原始语言标识。
    :return: 受支持的语言代码，无法识别时返回默认语言。
    """
    if not value:
        return DEFAULT_LOCALE
    text = value.split(".")[0].split("@")[0].replace("-", "_").strip()
    if text in SUPPORTED_LOCALES:
        return text
    lowered = text.lower()
    for code in SUPPORTED_LOCALES:
        if lowered == code or lowered.startswith(f"{code.split('_')[0]}_"):
            return code
    # 仅指定主语言时获取该语言的第一个变体（en → en_us，zh → zh_cn）。
    for code in SUPPORTED_LOCALES:
        if lowered == code.split("_")[0]:
            return code
    return DEFAULT_LOCALE


def resolve_locale(explicit: str | None = None, instance_locale: str | None = None) -> str:
    """按优先级确定界面语言。

    顺序为 ``--lang`` → ``AKARIBOT_LANG`` → 实例 ``akaribot.toml`` 的 locale → 系统 ``LC_ALL`` /
    ``LANG`` → 默认语言。

    :param explicit: 命令行明确指定的语言。
    :param instance_locale: 实例元数据中的语言。
    :return: 受支持的语言代码。
    """
    for candidate in (
        explicit,
        os.environ.get(LOCALE_ENV),
        instance_locale,
        os.environ.get("LC_ALL"),
        os.environ.get("LANG"),
    ):
        if candidate:
            return normalize(candidate)
    return DEFAULT_LOCALE


def _snapshot_locales(resolved: str) -> tuple[str, ...]:
    if resolved == DEFAULT_LOCALE:
        return (DEFAULT_LOCALE,)
    return (resolved, DEFAULT_LOCALE)


def _connect(target_locale: str | None = None) -> None:
    global _loaded_locales, _connected_namespace
    resolved = normalize(target_locale) if target_locale else _current()
    needed = _snapshot_locales(resolved)
    backend = _backend()
    active_namespace = getattr(backend, "_connected_namespace", None)
    same_namespace = _connected_namespace is not None and active_namespace == _connected_namespace
    if same_namespace and set(needed).issubset(_loaded_locales):
        return
    combined = tuple(dict.fromkeys((*_loaded_locales, *needed))) if same_namespace else needed
    namespace = f"{_NAMESPACE}-{'-'.join(combined)}"
    backend.build_locale_snapshot(list(combined), [locales_dir()], namespace, audit_terms=False)
    backend.connect_locale_snapshot(namespace)
    _loaded_locales = set(combined)
    _connected_namespace = namespace
    _cache.clear()


def locale(code: str | None = None) -> Any:
    """获取指定语言的 :class:`Locale`。

    :param code: 语言代码，省略时使用当前解析结果。
    :return: 可直接调用 ``.t()`` 方法的 :class:`Locale` 对象。
    """
    resolved = normalize(code) if code else _current()
    _connect(resolved)
    if resolved not in _cache:
        locale_cls = _backend().Locale
        _cache[resolved] = locale_cls(resolved, fallback_lng=[item for item in FALLBACK_LOCALES if item != resolved])
    return _cache[resolved]


_current_code = DEFAULT_LOCALE


def set_locale(code: str | None) -> str:
    """设置当前进程使用的语言。

    :param code: 语言代码或系统 locale 写法。
    :return: 实际生效的语言代码。
    """
    global _current_code
    _current_code = normalize(code)
    return _current_code


def current_locale() -> str:
    """返回当前语言代码。"""
    return _current_code


def _argv_locale() -> str | None:
    # typer 的 `help=` 在导入阶段求值，主回调在参数解析完成后才执行。
    # 此处提前读取 argv，使导入阶段获取命令行指定的语言以本地化 `--help`。
    argv = sys.argv[1:]
    for index, item in enumerate(argv):
        if item == "--lang" and index + 1 < len(argv):
            return argv[index + 1]
        if item.startswith("--lang="):
            return item.split("=", 1)[1]
    return None


def _current() -> str:
    global _current_code
    if _current_code == DEFAULT_LOCALE:
        _current_code = resolve_locale(_argv_locale())
    return _current_code


def t(key: str, **kwargs: Any) -> str:
    """获取本地化文案。

    :param key: 文案键，形如 ``cli.module.add.help``。
    :param kwargs: 插值参数。
    :return: 本地化后的文本。键不存在时按回退顺序查找，仍无法获取则返回键名。
    """
    return locale().t(key, **kwargs)
