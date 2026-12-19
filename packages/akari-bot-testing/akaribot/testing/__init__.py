"""测试框架的公开接口。

该模块按需解析并导出公开名称，延迟导入子模块。测试配置与合并日志目录的隔离发生在
:mod:`akaribot.testing.runner` 的导入阶段，而 ``python -m akaribot.testing`` 会先加载该模块。

若直接导入 ``.tester``（依赖 ``core.logger``），``akaribot.core`` 会在隔离环境变量生效前被导入，
导致 ``core.constants.path`` 将合并日志等路径固定至仓库目录。因此公开名称均在首次访问时解析。

该模块自身的辅助名称一律以下划线开头。公开名称由子模块并入，命名冲突会静默覆盖框架的公开 API
（例如 ``typing.Any`` 覆盖 ``expectations.Any`` 匹配器）。
"""

from __future__ import annotations

from importlib import import_module as _import_module
from importlib.util import find_spec as _find_spec
from typing import Any as _Any

_SUBMODULES = ("decorator", "expectations", "mock.config", "mock.environment", "tester", "timing")


def _load() -> None:
    for name in _SUBMODULES:
        module = _import_module(f"{__name__}.{name}")
        exported = getattr(module, "__all__", None) or [key for key in vars(module) if not key.startswith("_")]
        for key in exported:
            globals()[key] = getattr(module, key)


def __getattr__(name: str) -> _Any:
    """首次访问时解析公开名称。

    访问子模块名称时直接返回对应子模块，使 ``runner`` 的导入先于依赖 core 的 ``tester`` 执行，
    确保隔离环境变量生效后再解析路径。

    :param name: 属性名称。
    :return: 对应的对象。
    :raises AttributeError: 该名称不在任何子模块的公开接口内。
    """
    if not name.startswith("_") and _find_spec(f"{__name__}.{name}") is not None:
        return _import_module(f"{__name__}.{name}")
    _load()
    try:
        return globals()[name]
    except KeyError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None


def __dir__() -> list[str]:
    """列出公开名称，供交互式补全与文档工具使用。"""
    _load()
    return sorted(key for key in globals() if not key.startswith("_"))
