"""品牌资产定位顺序依次为 ``akari-bot-assets-brand`` 资源包、实例 ``assets/`` 与无资产回退。

立绘、标志与制作人员名单随 ``akari-bot-assets-brand`` 资源包分发，同时允许实例目录覆盖，
以便部署者替换自定义标志。

按上述顺序查找，任一级存在对应文件即采用。均未找到时返回 ``None``，由调用方确定回退处理，
避免 ``~about`` 因缺少图片而导致整条命令失败。
"""

from __future__ import annotations

from pathlib import Path

from akaribot.core.paths import Paths

BRAND_PACKAGE = "akaribot.assets.brand"


def _package_brand_dir() -> Path | None:
    try:
        module = __import__(BRAND_PACKAGE, fromlist=["brand_dir"])
    except ImportError:
        return None
    directory = Path(str(module.brand_dir()))
    return directory if directory.is_dir() else None


def find_brand_asset(name: str) -> Path | None:
    """按“资源包 → 实例 assets”的顺序定位品牌资产。

    :param name: 文件名，例如 ``character_marked.png``。
    :return: 存在的文件路径，2 处均未找到时返回 ``None``。
    """
    directory = _package_brand_dir()
    if directory is not None:
        candidate = directory / name
        if candidate.is_file():
            return candidate
    fallback = Paths.assets / name
    return fallback if fallback.is_file() else None
