"""emotes 资源包，作为 ``assets/emotes/`` 的包内入口，仅暴露 :func:`emotes_dir` 定位函数。

``akaribot/assets/`` 是 PEP 420 命名空间目录，不得放置 ``__init__.py``，因为 fonts 等资源包共用此前缀。
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

__all__ = ["emotes_dir"]


def emotes_dir() -> Path:
    """获取 emotes 资源根目录（``common`` / ``captcha_held`` / ``typing`` 均在其下）。"""
    return Path(str(files(__package__)))
