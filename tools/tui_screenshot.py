"""TUI 截图工具，无界面渲染指定页面并导出 SVG 与 PNG。

Textual 的截图沿用 Rich 的 SVG 导出，而 Rich 按字符数计算 ``textLength``。中文等宽字符占
2 个单元格，宽度却按 1 个字符计算，导出后会被横向压扁并与相邻字符重叠。

该工具在导出后按单元格重新排版文字，将每段文字拆分为单个字素簇，居中放入所属单元格并补充中文字体回退。
同时移除模板中的 CDN 字体声明，确保离线环境快速渲染且排版稳定。

页面数据默认来自 TUI 内置的自检快照，同一份代码重复截取所得的内容相同。指定 ``--live``
时读取当前实例的真实数据，内容随实例状态变化。

位图由重排后的 SVG 渲染。优先使用 resvg、rsvg-convert 或 cairosvg，三者均不可用时回退至
Chromium 系浏览器的无界面模式。可用环境变量 ``CHROME_PATH`` 指定浏览器路径。

用法：
    uv run python tools/tui_screenshot.py                          # 截取概览页，同时输出 SVG 与 PNG
    uv run python tools/tui_screenshot.py --page modules -o tui-modules.png
    uv run python tools/tui_screenshot.py --all -o docs/public/tui --format png --theme light
"""

from __future__ import annotations

import argparse
import asyncio
import html
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

from rich.cells import get_character_cell_size

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 默认终端尺寸采用常见终端大小，为 110 列 30 行。侧边栏占 18 列后正文仍有足够宽度，各页面无需滚动。
DEFAULT_SIZE = (110, 30)

_TEXT_PATTERN = re.compile(r"<text\b([^>]*)>(.*?)</text>", re.S)
_ATTRIBUTE_PATTERN = re.compile(r'([\w-]+)="([^"]*)"')
_VIEW_BOX_PATTERN = re.compile(r'viewBox="0 0 ([\d.]+) ([\d.]+)"')
_FONT_FACE_PATTERN = re.compile(r"\s*@font-face \{[^}]*\}", re.S)

# Rich 的模板仅声明 Fira Code 与 monospace，并且使用 @font-face 从 CDN 获取字体。reflow_text
# 会移除字体声明，因此字体仅能从本机加载。等宽 ASCII 必须排在中文字体之前，否则西文会按比例
# 字形排布，终端网格随之错位。缺少中文字形时依次回退至各平台的常见字体。
_MATRIX_FONT = "font-family: Fira Code, monospace;"
_CJK_FONT_STACK = (
    'font-family: "Fira Code", "FiraCode-Regular", "Sarasa Mono SC", "Noto Sans Mono CJK SC", '
    '"Noto Sans CJK SC", "Menlo", "Consolas", "DejaVu Sans Mono", "PingFang SC", "Hiragino Sans GB", '
    '"Microsoft YaHei", monospace;'
)

# 浏览器回退仅使用 Chromium 系，可用 CHROME_PATH 指定安装位置。
_CHROME_ENV = "CHROME_PATH"
_MAC_BROWSERS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Microsoft Edge Beta.app/Contents/MacOS/Microsoft Edge Beta",
)

# 演示用模块列表，名称与包名来自当前仓库且数值固定，确保默认截取结果保持一致。
_DEMO_MODULES = (
    {
        "name": "wiki",
        "dist": "akari-bot-module-wiki",
        "version": "0.2.0",
        "summary": "MediaWiki 查询",
        "state": "installed",
        "kind": "module",
        "provides_modules": ("wiki",),
    },
    {
        "name": "mcmod",
        "dist": "akari-bot-module-mcmod",
        "version": "0.1.1",
        "summary": "MC 百科查询",
        "state": "installed",
        "kind": "module",
        "provides_modules": ("mcmod",),
    },
    {
        "name": "arcaea",
        "dist": "akari-bot-module-arcaea",
        "version": "0.1.3",
        "summary": "Arcaea 查分与信息",
        "state": "installed",
        "kind": "module",
        "provides_modules": ("arcaea", "arcaea-rss"),
    },
    {
        "name": "bilibili",
        "dist": "akari-bot-module-bilibili",
        "version": "0.1.0",
        "summary": "哔哩哔哩动态与直播",
        "state": "installed",
        "kind": "module",
        "provides_modules": ("bilibili",),
    },
)

# “加载状态”列根据模块加载状态映射生成，缺失时展示为未知，因此演示数据一并提供该映射。
_DEMO_LOAD_STATES = {"wiki": True, "mcmod": True, "arcaea": True, "arcaea-rss": False, "bilibili": True}


def parse_size(value: str) -> tuple[int, int]:
    """将 ``110x30`` 形式的尺寸解析为列数与行数。

    :param value: 尺寸文本。
    :return: ``(列, 行)``。
    """
    columns, _, rows = value.lower().partition("x")
    try:
        size = (int(columns), int(rows))
    except ValueError as error:
        raise argparse.ArgumentTypeError("尺寸格式应为“列x行”，例如 110x30") from error
    if size[0] < 40 or size[1] < 12:
        raise argparse.ArgumentTypeError("尺寸过小，至少为 40x12")
    return size


def parse_keys(value: str) -> tuple[str, ...]:
    """将 ``n,enter`` 形式的按键序列拆分为按键名称。

    :param value: 逗号分隔的按键名称。
    :return: 按键序列。
    """
    return tuple(part.strip() for part in value.split(",") if part.strip())


def split_clusters(text: str) -> list[str]:
    """将一段文字拆分为不可再分的字素簇。

    组合符与零宽连接符必须跟随前一个字符，单独拆分会导致屏幕上显示为 2 个字形。

    :param text: 待拆分的文字。
    :return: 字素簇序列。
    """
    clusters: list[str] = []
    for character in text:
        width = get_character_cell_size(character)
        joined = bool(clusters) and (width == 0 or character == "\u200d" or clusters[-1].endswith("\u200d"))
        if joined:
            clusters[-1] += character
        else:
            clusters.append(character)
    return clusters


def detect_cell_width(svg: str) -> float:
    """从仅包含窄字符的文字片段推算单元格宽度。

    字符宽度取决于字体，随字体不同而变化。单元格宽度按各片段 ``textLength`` 与单元格数之比
    的中位数推算，避免个别异常片段干扰。

    :param svg: Rich 导出的 SVG 文本。
    :return: 单元格宽度。
    """
    ratios: list[float] = []
    for attributes, content in _iter_text(svg):
        if "textLength" not in attributes:
            continue
        text = html.unescape(content).replace("\u00a0", " ")
        cells = sum(get_character_cell_size(character) for character in text)
        if not text.strip() or cells != len(text):
            continue
        ratios.append(float(attributes["textLength"]) / cells)
    return statistics.median(ratios) if ratios else 12.2


def _iter_text(svg: str) -> list[tuple[dict[str, str], str]]:
    return [(dict(_ATTRIBUTE_PATTERN.findall(match.group(1))), match.group(2)) for match in _TEXT_PATTERN.finditer(svg)]


def _render_cluster(attributes: dict[str, str], cluster: str, center: float, y: str) -> str:
    # 逐字定位不需要 textLength，保留它会导致浏览器将单个字符拉伸至整行宽度。
    parts = [f'{name}="{value}"' for name, value in attributes.items() if name not in {"x", "y", "textLength"}]
    parts.append(f'x="{center:g}"')
    parts.append(f'y="{y}"')
    parts.append('text-anchor="middle"')
    escaped = html.escape(cluster, quote=False).replace(" ", "&#160;")
    return f"<text {' '.join(parts)}>{escaped}</text>"


def reflow_text(svg: str) -> str:
    """按单元格重排 SVG 中的文字，补充中文字体回退并移除远端字体。

    标题等未设置 ``textLength`` 属性的文字沿用浏览器的自然排版。

    :param svg: Rich 导出的 SVG 文本。
    :return: 重排后的 SVG 文本。
    """
    cell_width = detect_cell_width(svg)

    def replace(match: re.Match[str]) -> str:
        attributes, content = match.group(1), match.group(2)
        parsed = dict(_ATTRIBUTE_PATTERN.findall(attributes))
        if "textLength" not in parsed:
            return match.group(0)
        text = html.unescape(content).replace("\u00a0", " ")
        if not text or "x" not in parsed or "y" not in parsed:
            return match.group(0)
        origin = float(parsed["x"])
        rendered: list[str] = []
        offset = 0
        for cluster in split_clusters(text):
            cells = max(1, sum(get_character_cell_size(character) for character in cluster))
            # 空格仅占位且不可见，逐字输出时可以直接跳过。
            if cluster.strip():
                center = origin + (offset + cells / 2) * cell_width
                rendered.append(_render_cluster(parsed, cluster, center, parsed["y"]))
            offset += cells
        return "".join(rendered)

    fixed = _TEXT_PATTERN.sub(replace, svg)
    fixed = _FONT_FACE_PATTERN.sub("", fixed)
    return fixed.replace(_MATRIX_FONT, _CJK_FONT_STACK)


async def capture(
    page_key: str,
    *,
    size: tuple[int, int],
    theme: str,
    live: bool,
    keys: tuple[str, ...] = (),
) -> str:
    """无界面运行 TUI 并导出指定页面的 SVG。

    :param page_key: 页面键，取值参见 :data:`akaribot.cli.tui.app.PAGES`。
    :param size: 虚拟终端尺寸。
    :param theme: ``dark`` 或 ``light``。
    :param live: 为 True 时读取当前实例的真实数据，否则使用自检快照。
    :param keys: 页面就绪后依次按下的按键，用于截取弹窗与子页面。
    :return: SVG 文本。
    """
    from akaribot.cli import i18n
    from akaribot.cli.tui import _compat as compat, context
    from akaribot.cli.tui.app import PAGES, TuiApp

    title_key = next((title for key, title, _ in PAGES if key == page_key), "cli.tui.app.title")
    if not live:
        from akaribot.cli.tui.modules import ModuleRecord, StaticModuleSource
        from akaribot.cli.tui.selfcheck import self_check_sources

        sources = self_check_sources()
        module_source = StaticModuleSource(
            [ModuleRecord(**record) for record in _DEMO_MODULES],
            load_states=_DEMO_LOAD_STATES,
        )
    else:
        # 命令行入口在启动界面前记录了当前实例，直接构造应用实例时补充该步骤，
        # 否则标题栏缺少实例名称，与正常启动的界面不一致。
        from akaribot.cli.instance import default_instance_root

        context.set_active_root(default_instance_root())
        sources = {}
        module_source = None

    app = TuiApp(source=module_source, sources=sources, initial_page=page_key)
    async with compat.app_test(app, size=size) as pilot:
        await pilot.pause()
        page = app.page(page_key)
        await page.wait_for_idle()
        await pilot.pause()
        if theme == "light":
            app.theme = compat.AKARI_THEME_LIGHT
            await pilot.pause()
        for key in keys:
            await pilot.press(key)
            await pilot.pause()
        if keys:
            # 弹窗与子页面在按键处理返回后才完成初始化，此处等待界面加载完成。
            await asyncio.sleep(0.3)
            await pilot.pause()
        return reflow_text(app.export_screenshot(title=f"{TuiApp.TITLE} — {i18n.t(title_key)}"))


def _svg_size(svg: str) -> tuple[int, int]:
    # 位图按画布尺寸设置视口，使渲染区域与画布完全贴合。
    match = _VIEW_BOX_PATTERN.search(svg)
    if match is None:
        raise SystemExit("SVG 缺少 viewBox，无法渲染位图")
    return math.ceil(float(match.group(1))), math.ceil(float(match.group(2)))


def _browser_binary() -> str | None:
    # 仅接受 Chromium 系浏览器，它们的截图参数一致，可直接复用系统已有浏览器。
    override = os.environ.get(_CHROME_ENV)
    if override and Path(override).exists():
        return override
    for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
        found = shutil.which(name)
        if found:
            return found
    for path in _MAC_BROWSERS:
        if Path(path).exists():
            return path
    return None


def _render_cairosvg(svg_path: Path, png_path: Path, *, scale: int) -> bool:
    # cairosvg 依赖本机 cairo，缺失时导入即失败，按不可用处理。
    try:
        import cairosvg
    except (ImportError, OSError):
        return False
    try:
        cairosvg.svg2png(url=str(svg_path), write_to=str(png_path), scale=scale)
    except Exception:
        return False
    return png_path.exists() and png_path.stat().st_size > 0


def _rasterize(svg_path: Path, png_path: Path, *, scale: int) -> str:
    # 视口按 viewBox 尺寸设置，再用 scale 放大像素比，各后端生成的像素尺寸一致。
    # 渲染依赖本机字体，优先使用仅渲染 SVG 的渲染器，减少与浏览器默认样式的相互干扰。
    # 返回值是后端名称，写入输出便于排查字体差异。
    width, height = _svg_size(svg_path.read_text(encoding="utf-8"))
    png_path.parent.mkdir(parents=True, exist_ok=True)
    browser = _browser_binary()
    profile = Path(tempfile.mkdtemp(prefix="tui-screenshot-")) if browser else None
    attempts: list[tuple[str, list[str] | None]] = []
    if shutil.which("resvg"):
        attempts.append(("resvg", ["resvg", "--zoom", str(scale), str(svg_path), str(png_path)]))
    if shutil.which("rsvg-convert"):
        attempts.append(("rsvg-convert", ["rsvg-convert", "-z", str(scale), "-o", str(png_path), str(svg_path)]))
    attempts.append(("cairosvg", None))
    if browser is not None and profile is not None:
        attempts.append(
            (
                "chromium",
                [
                    browser,
                    "--headless=new",
                    "--disable-gpu",
                    "--no-sandbox",
                    "--disable-breakpad",
                    "--disable-crash-reporter",
                    "--hide-scrollbars",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--run-all-compositor-stages-before-draw",
                    "--virtual-time-budget=8000",
                    f"--user-data-dir={profile}",
                    f"--force-device-scale-factor={scale}",
                    f"--window-size={width},{height}",
                    f"--screenshot={png_path}",
                    svg_path.as_uri(),
                ],
            )
        )
    failures: list[str] = []
    try:
        for name, command in attempts:
            if png_path.exists():
                png_path.unlink()
            if command is None:
                if _render_cairosvg(svg_path, png_path, scale=scale):
                    return name
                failures.append(f"{name}：不可用")
                continue
            result = subprocess.run(command, capture_output=True, text=True, check=False)
            if png_path.exists() and png_path.stat().st_size > 0:
                return name
            detail = (result.stderr.strip().splitlines() or [str(result.returncode)])[-1]
            failures.append(f"{name}：{detail}")
    finally:
        if profile is not None:
            shutil.rmtree(profile, ignore_errors=True)
    tried = "\n".join(f"  - {item}" for item in failures)
    raise SystemExit(
        "未找到可用的位图渲染器，请安装 resvg、rsvg-convert 或 cairosvg，"
        f"或通过 {_CHROME_ENV} 指定 Chromium 系浏览器。\n已尝试：\n{tried}"
    )


def _output_paths(output: Path | None, page_key: str, fmt: str, single: bool) -> dict[str, Path]:
    # 通过 -o 指定带后缀的文件名时按该文件名输出，另一格式在相同目录下使用同名文件。其余情况一律视为目录。
    formats = ["svg", "png"] if fmt == "both" else [fmt]
    if output is not None and single and output.suffix.lower() in {".svg", ".png"}:
        explicit = output.suffix.lower().lstrip(".")
        requested = [explicit, *(name for name in formats if name != explicit)]
        return {name: output if name == explicit else output.with_suffix(f".{name}") for name in requested}
    base = output or Path()
    return {name: base / f"tui-{page_key}.{name}" for name in formats}


def _write(target: Path, svg: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(svg, encoding="utf-8")


async def _run(args: argparse.Namespace) -> int:
    from akaribot.cli.i18n import SUPPORTED_LOCALES, set_locale
    from akaribot.cli.tui.app import PAGES

    page_keys = [key for key, _, _ in PAGES]
    if args.page not in page_keys:
        raise SystemExit(f"未知页面 {args.page}，可选页面：{', '.join(page_keys)}")
    if args.lang not in SUPPORTED_LOCALES:
        raise SystemExit(f"未知语言 {args.lang}，可选语言：{', '.join(SUPPORTED_LOCALES)}")
    # 按键可能触发新建、删除这类改动，批量截图时不允许按下。
    if args.all and args.keys:
        raise SystemExit("不能同时指定 --all 与 --keys，因为 --keys 仅适用于单页截图")
    set_locale(args.lang)

    selected = page_keys if args.all else [args.page]
    output = Path(args.out).expanduser() if args.out else None
    single = len(selected) == 1
    for page_key in selected:
        svg = await capture(page_key, size=args.size, theme=args.theme, live=args.live, keys=args.keys)
        targets = _output_paths(output, page_key, args.format, single)
        if "svg" in targets:
            source = targets["svg"]
        else:
            source = Path(tempfile.mkdtemp(prefix="tui-svg-")) / f"tui-{page_key}.svg"
        _write(source, svg)
        if "svg" in targets:
            print(source.resolve())
        if "png" in targets:
            backend = _rasterize(source, targets["png"], scale=args.scale)
            print(f"{targets['png'].resolve()}  [{backend}]")
        if "svg" not in targets:
            source.unlink(missing_ok=True)
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="无界面截取 AkariBot TUI 页面并导出 SVG 与 PNG")
    parser.add_argument("--page", default="dashboard", help="页面键，默认为 dashboard")
    parser.add_argument("--all", action="store_true", help="截取全部页面，此时 --out 视为输出目录")
    parser.add_argument("--size", type=parse_size, default=DEFAULT_SIZE, help="终端尺寸，默认为 110x30")
    parser.add_argument("--theme", choices=("dark", "light"), default="dark", help="界面主题，默认为 dark")
    parser.add_argument("--lang", default="zh_cn", help="界面语言，默认为 zh_cn")
    parser.add_argument("--live", action="store_true", help="读取当前实例的真实数据，省略时使用自检快照")
    parser.add_argument("--keys", type=parse_keys, default=(), help="页面就绪后依次按下的按键序列，以逗号分隔")
    parser.add_argument("--format", choices=("svg", "png", "both"), default="both", help="输出格式，默认为 both")
    parser.add_argument("--scale", type=int, default=2, help="位图像素倍数，默认为 2")
    parser.add_argument("-o", "--out", default=None, help="输出文件或目录，按文件后缀自动识别格式，默认为 tui-<页面>")
    return parser


def main(argv: list[str] | None = None) -> int:
    """命令行入口。"""
    return asyncio.run(_run(_parser().parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
