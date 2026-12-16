"""品牌资源包的内容与立绘保真度测试。"""

from pathlib import Path

from akaribot.assets.brand import brand_dir
from akaribot.testing import Tester, func_case

# 原件规格为 2000×2000 全彩 RGBA，降采样或转换调色板均会导致画面明显模糊。
CHARACTER_SIZE = (2000, 2000)
CHARACTER_MODE = "RGBA"
# 体积下限取原件的约七成，正常的重新导出会高于该值，有损压缩则远低于该值。
CHARACTER_MIN_BYTES = 2 * 1024 * 1024

REQUIRED_FILES = (
    "character_marked.png",
    "character_dress_detail.png",
    "akaribot_logo.png",
    "akaribot_logo_dark.png",
    "akaribot_avatar.jpg",
    "credits.txt",
    "LICENSE",
)


REQUIRED_PIXEL_FILES = (
    "preview.py",
    "characters/akari/arms.py",
    "review/index.html",
    "review/preview.js",
    "review/directions.png",
    "review/expressions.png",
    "review/adjacent.png",
    "review/stories.png",
    "review/terminal.png",
)


def _test_brand_dir_holds_every_asset():
    directory = brand_dir()
    pixel = directory / "pixel"
    return (
        all((directory / name).is_file() for name in REQUIRED_FILES)
        and all((pixel / f"akari_{size}.png").is_file() for size in (25, 50, 100))
        and all((pixel / name).is_file() for name in REQUIRED_PIXEL_FILES)
    )


def _test_character_artwork_keeps_original_fidelity():
    from PIL import Image

    path = brand_dir() / "character_marked.png"
    with Image.open(path) as image:
        size = image.size
        mode = image.mode
    return size == CHARACTER_SIZE and mode == CHARACTER_MODE and path.stat().st_size >= CHARACTER_MIN_BYTES


def _test_logo_is_a_readable_png():
    from PIL import Image

    path = brand_dir() / "akaribot_logo.png"
    with Image.open(path) as image:
        image.verify()
        size = image.size
    return size[0] > 0 and size[1] > 0 and path.stat().st_size > 1024


def _test_dark_logo_is_a_readable_png():
    from PIL import Image

    path = brand_dir() / "akaribot_logo_dark.png"
    with Image.open(path) as image:
        image.verify()
        size = image.size
    return size[0] > 0 and size[1] > 0 and path.stat().st_size > 1024


def _test_credits_is_not_empty():
    text = (brand_dir() / "credits.txt").read_text(encoding="utf-8").strip()
    return len(text) > 0


def _test_license_is_bundled_with_the_artwork():
    text = (brand_dir() / "LICENSE").read_text(encoding="utf-8")
    return "OasisAkari" in text and "SAWARATSUKI" in text


def _test_no_stray_build_artifacts_beside_the_assets():
    directory = Path(brand_dir())
    # `.DS_Store` 由访达写入，不属于打包产物，其存在不应导致测试用例失败。
    allowed = {*REQUIRED_FILES, "__init__.py", "manifest.toml", "__pycache__", "docs", "pixel", ".DS_Store"}
    return all(child.name in allowed for child in directory.iterdir())


@func_case
async def test_brand_assets(tester: Tester):
    """akaribot.assets.brand 品牌资产内容与保真度测试"""
    await tester.test(_test_brand_dir_holds_every_asset, "资产与许可证齐全")
    await tester.test(_test_character_artwork_keeps_original_fidelity, "立绘保持原件规格")
    await tester.test(_test_logo_is_a_readable_png, "日间标志可解码且非空")
    await tester.test(_test_dark_logo_is_a_readable_png, "夜间标志可解码且非空")
    await tester.test(_test_credits_is_not_empty, "制作人员名单非空")
    await tester.test(_test_license_is_bundled_with_the_artwork, "许可证随资源一同分发")
    await tester.test(_test_no_stray_build_artifacts_beside_the_assets, "资源目录无打包残留")
    return tester
