"""品牌资源包入口，仅提供 :func:`brand_dir` 定位函数。

``akaribot/assets/`` 为 PEP 420 命名空间目录，禁止放置 ``__init__.py``，因为字体、表情等资源包共用该前缀。

该包存放原始品牌资产，包括角色立绘 ``character_marked.png``、标志 ``akaribot_logo.png`` 与制作人员名单 ``credits.txt``。

相关文件由画师提供并保留全部权利（参见同目录 ``LICENSE``），必须保留原件，避免重新编码导致画面模糊。需要控制体积时应调整使用方展示参数。
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

__all__ = ["brand_dir"]


def brand_dir() -> Path:
    """获取品牌资源根目录，立绘、标志与制作人员名单均位于该目录下。"""
    return Path(str(files(__package__)))
