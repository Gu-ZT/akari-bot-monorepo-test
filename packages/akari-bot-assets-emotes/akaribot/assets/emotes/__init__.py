"""表情资源包入口，仅提供 :func:`emotes_dir` 定位函数。

``akaribot/assets/`` 为 PEP 420 命名空间目录，禁止放置 ``__init__.py``，因为字体、品牌等资源包共用该前缀。
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

__all__ = ["emotes_dir"]


def emotes_dir() -> Path:
    """获取表情资源根目录，``common``、``captcha_held`` 与 ``typing`` 均位于该目录下。"""
    return Path(str(files(__package__)))
