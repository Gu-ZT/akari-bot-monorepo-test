"""fonts 资源包，作为 ``assets/fonts/`` 的包内入口，仅暴露 :func:`fonts_dir` 定位函数。

``akaribot/assets/`` 是 PEP 420 命名空间目录，不得放置 ``__init__.py``，因为 emotes 等资源包共用此前缀。
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

__all__ = ["fonts_dir"]


def fonts_dir() -> Path:
    """获取字体资源根目录（Noto Sans CJK 与 Noto Sans Symbols2 均在其下）。"""
    return Path(str(files(__package__)))
