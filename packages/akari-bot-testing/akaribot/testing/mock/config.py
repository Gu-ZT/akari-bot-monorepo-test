"""测试期间的配置项模拟对象。

配置模板的属性访问每次都通过 ``CFGManager.get()`` 取值，替换该入口即可在内存中覆盖配置项，保持磁盘文件只读，退出上下文后自动恢复原值。
"""

from contextlib import AbstractContextManager
from typing import Any
from unittest.mock import patch

from akaribot.core.config import CFGManager

_MISSING = object()

_original_get = CFGManager.get
_overrides: dict[tuple[str | None, bool, str], Any] = {}
# patch 由最外层上下文持有，嵌套进入时不重复替换，避免被内层退出提前还原。
_patcher: Any = None
_depth = 0


def _normalize_table(table_name: str | None, secret: bool) -> tuple[str | None, bool]:
    if not table_name:
        return table_name, secret
    table_name = table_name.lower()
    # 与 CFGManager 的表名规范化保持一致，secret 与 *_secret 均指向 config 文件的密钥表。
    if table_name == "secret":
        return "config", True
    if table_name.endswith("_secret"):
        return table_name.removesuffix("_secret"), True
    return table_name, secret


def _field_key(config_cls: type, name: str) -> tuple[str | None, bool, str]:
    fields = getattr(config_cls, "__config_fields__", None)
    if not isinstance(fields, dict) or name not in fields:
        raise AttributeError(f"{config_cls.__name__} has no config field {name!r}")
    field = fields[name]
    table_name, secret = _normalize_table(field.get("table_name"), bool(field.get("secret")))
    return table_name, secret, str(field.get("q", name)).lower()


def _lookup(q: str, table_name: str | None, secret: bool, global_: bool) -> Any:
    q = q.lower()
    table_name, secret = _normalize_table(table_name, secret)
    value = _overrides.get((table_name, secret, q), _MISSING)
    if value is not _MISSING:
        return value
    if table_name is None:
        # 未限定表名的读取仅在 config.toml 内查找，或按 _global 遍历全部配置表。
        candidates = [
            value
            for (candidate_table, candidate_secret, candidate_q), value in _overrides.items()
            if candidate_q == q and candidate_secret == secret and (global_ or candidate_table in (None, "config"))
        ]
        if len(candidates) == 1:
            return candidates[0]
    return _MISSING


def _mock_get(
    q: str,
    default: Any = None,
    cfg_type: type | tuple | None = None,
    secret: bool = False,
    table_name: str | None = None,
    _global: bool = False,
    _generate: bool = False,
    standalone_comment_keys: tuple[str, ...] = (),
) -> Any:
    # 生成模式写入模板默认值，此处跳过测试覆盖值以免污染生成的配置。
    if not _generate:
        value = _lookup(q, table_name, secret, _global)
        if value is not _MISSING:
            return value
    return _original_get(q, default, cfg_type, secret, table_name, _global, _generate, standalone_comment_keys)


def _install() -> None:
    global _depth, _patcher
    if _depth == 0:
        _patcher = patch.object(CFGManager, "get", _mock_get)
        _patcher.start()
    _depth += 1


def _uninstall() -> None:
    global _depth, _patcher
    _depth -= 1
    if _depth == 0:
        patcher, _patcher = _patcher, None
        patcher.stop()


class mock_config(AbstractContextManager[None]):
    """在上下文内临时覆盖配置项。

    覆盖仅作用于进程内的配置读取，磁盘配置文件保持原样，退出后恢复原取值。

    :param config_cls: 配置模板类，例如 ``CoreConfig``。
    :param values: 字段名称与临时取值，形如 ``use_emote=True``。
    """

    def __init__(self, config_cls: type, /, **values: Any):
        if not values:
            raise ValueError("mock_config requires at least one config field.")
        # 先解析全部字段，避免字段名称有误时已写入的覆盖值残留。
        self._entries = [(_field_key(config_cls, name), value) for name, value in values.items()]
        self._saved: list[list[tuple[tuple[str | None, bool, str], Any]]] = []

    def __enter__(self) -> None:
        saved = [(key, _overrides.get(key, _MISSING)) for key, _ in self._entries]
        self._saved.append(saved)
        for key, value in self._entries:
            _overrides[key] = value
        _install()

    def __exit__(self, *exc_info: object) -> None:
        for key, previous in reversed(self._saved.pop()):
            if previous is _MISSING:
                _overrides.pop(key, None)
            else:
                _overrides[key] = previous
        _uninstall()


__all__ = ["mock_config"]
