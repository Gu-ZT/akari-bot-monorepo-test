"""品牌资产定位的回退顺序测试，依次回退至资源包、实例 assets 与空值。

品牌资产属于 core 的 `full` 可选依赖组（extra），最小化安装的 core（`akaribot init --minimal`）不包含资源包，
部署者也可能将图片放在实例 `assets/` 中覆盖默认值。

2 条路径均需要正常生效，2 处均不存在时必须返回 `None` 供调用方回退，避免 `~about` 缺少图片导致命令失败
或 SMTP 报告缺少标志导致邮件无法发送。
"""

import tempfile
from pathlib import Path
from unittest.mock import patch

from akaribot.core.utils import brand
from akaribot.testing import Tester, func_case

ASSET = "character_marked.png"


def _test_package_asset_wins():
    with tempfile.TemporaryDirectory(prefix="akari-brand-") as raw:
        package_dir = Path(raw) / "package"
        instance_dir = Path(raw) / "instance"
        for directory in (package_dir, instance_dir):
            directory.mkdir()
            (directory / ASSET).write_text("x", encoding="utf-8")
        with (
            patch.object(brand, "_package_brand_dir", return_value=package_dir),
            patch.object(brand.Paths, "assets", instance_dir),
        ):
            found = brand.find_brand_asset(ASSET)
    return found == package_dir / ASSET


def _test_instance_asset_is_the_fallback():
    with tempfile.TemporaryDirectory(prefix="akari-brand-") as raw:
        instance_dir = Path(raw) / "instance"
        instance_dir.mkdir()
        (instance_dir / ASSET).write_text("x", encoding="utf-8")
        with (
            patch.object(brand, "_package_brand_dir", return_value=None),
            patch.object(brand.Paths, "assets", instance_dir),
        ):
            found = brand.find_brand_asset(ASSET)
    return found == instance_dir / ASSET


def _test_missing_everywhere_returns_none():
    with tempfile.TemporaryDirectory(prefix="akari-brand-") as raw:
        instance_dir = Path(raw) / "instance"
        instance_dir.mkdir()
        with (
            patch.object(brand, "_package_brand_dir", return_value=None),
            patch.object(brand.Paths, "assets", instance_dir),
        ):
            found = brand.find_brand_asset(ASSET)
    return found is None


def _test_package_without_the_named_asset_falls_through():
    with tempfile.TemporaryDirectory(prefix="akari-brand-") as raw:
        package_dir = Path(raw) / "package"
        instance_dir = Path(raw) / "instance"
        for directory in (package_dir, instance_dir):
            directory.mkdir()
        (instance_dir / ASSET).write_text("x", encoding="utf-8")
        with (
            patch.object(brand, "_package_brand_dir", return_value=package_dir),
            patch.object(brand.Paths, "assets", instance_dir),
        ):
            found = brand.find_brand_asset(ASSET)
    return found == instance_dir / ASSET


def _test_uninstalled_package_is_not_an_error():
    with tempfile.TemporaryDirectory(prefix="akari-brand-") as raw:
        instance_dir = Path(raw) / "instance"
        instance_dir.mkdir()
        with (
            patch.object(brand, "_package_brand_dir", return_value=None),
            patch.object(brand.Paths, "assets", instance_dir),
        ):
            try:
                brand.find_brand_asset("akaribot_logo.png")
            except Exception:  # noqa: BLE001 - 任何异常均视作测试失败。
                return False
    return True


def _test_real_install_resolves_the_shipped_assets():
    directory = brand._package_brand_dir()
    if directory is None:
        return True
    return all(
        brand.find_brand_asset(name) is not None
        for name in ("character_marked.png", "akaribot_logo.png", "credits.txt")
    )


@func_case
async def test_brand_lookup(tester: Tester):
    """core.utils.brand 品牌资产查找回退测试"""
    await tester.test(_test_package_asset_wins, "资源包优先")
    await tester.test(_test_instance_asset_is_the_fallback, "实例 assets 作为回退")
    await tester.test(_test_missing_everywhere_returns_none, "2 处均不存在时返回 None")
    await tester.test(_test_package_without_the_named_asset_falls_through, "包内缺少该文件时继续回退")
    await tester.test(_test_uninstalled_package_is_not_an_error, "资源包未安装时正常返回")
    await tester.test(_test_real_install_resolves_the_shipped_assets, "已安装环境下 3 份资产均可定位")
    return tester
