"""面向模块作者的公开 API 模块。

模块包仅依赖该模块。core 内部模块在重构中可以自由移动，模块端的导入路径保持不变。
平台适配器另有 :mod:`core.api.adapters` 收录仅适配器使用的工具。

具体导入集中在 :mod:`core.api.base`，该模块仅做转发。导入阶段不依赖实例配置，``core.api.base``
的导入块在配置缺失时会整体中断，未绑定的名称由该模块的 ``__getattr__`` 在首次访问时重试，因此
CLI 与发现层可以在配置就绪之前安全导入该模块并读取 ``__api_version__``。
"""

from __future__ import annotations

from typing import Any

from akaribot.core.api import base as _base
from akaribot.core.constants.exceptions import ConfigFileNotFound
from akaribot.core.registry import CORE_API_VERSION

# 与发现层共用同一常量，registry 的 requires_core_api 校验规则据此检查包兼容性。方向必须是
# core.api 依赖 core.registry —— registry 被 core.component 等模块在导入阶段引用，反向依赖会成环。
__api_version__ = CORE_API_VERSION

__all__ = ["__api_version__", *_base.__all__]

try:
    # 复制 base 已解析的名称。配置缺失时该导入会在中途中断，其余名称留给 __getattr__。
    from akaribot.core.api.base import *
except ConfigFileNotFound:
    pass


def __getattr__(name: str) -> Any:
    """
    代理至实现模块，使配置缺失时未绑定的名称在首次访问时重试。

        :param name: 公开接口名。
        :return: 名称对应的对象。
        :raises AttributeError: 该名称不在公开接口承诺的清单内。
    """
    return getattr(_base, name)
