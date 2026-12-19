"""字体资源包入口，仅提供 :func:`fonts_dir` 定位函数。

``akaribot/assets/`` 为 PEP 420 命名空间目录，禁止放置 ``__init__.py``，因为表情、品牌等资源包共用该命名空间。
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

__all__ = ["fonts_dir"]


def fonts_dir() -> Path:
    """返回字体资源根目录路径，Noto Sans CJK 与 Noto Sans Symbols2 字体文件均位于该目录下。"""
    return Path(str(files(__package__)))
