from pathlib import Path
from typing import Literal, cast
from typing import TYPE_CHECKING

from akari_bot_webrender.functions.main import WebRender
from akari_bot_webrender.functions.options import (
    ElementScreenshotOptions,
    PageScreenshotOptions,
    SourceOptions,
    StatusOptions,
    SectionScreenshotOptions,
    LegacyScreenshotOptions,
    RawOptions,
    ReplaceElementScreenshotOptions,
)

from akaribot.core.utils.func import format_url
from akaribot.core.config.webrender import WebRenderConfig
from akaribot.core.constants.path import logs_path
from akaribot.core.logger import Logger

if TYPE_CHECKING:
    enable_web_render: bool
    remote_web_render_url: str
    web_render_browser: str
    browser_executable_path: str
    remote_only: bool


def _enable_web_render() -> bool:
    if "enable_web_render" in globals():
        return bool(globals()["enable_web_render"])
    return bool(WebRenderConfig.enable)


def _remote_web_render_url() -> str:
    if "remote_web_render_url" in globals():
        return str(globals()["remote_web_render_url"])
    return format_url(WebRenderConfig.remote_web_render_url)


def _web_render_browser() -> str:
    if "web_render_browser" in globals():
        return str(globals()["web_render_browser"])
    return cast(Literal["chrome", "chromium", "firefox"], WebRenderConfig.browser_type)


def _browser_executable_path() -> str:
    if "browser_executable_path" in globals():
        return str(globals()["browser_executable_path"])
    return WebRenderConfig.browser_executable_path


def _remote_only() -> bool:
    if "remote_only" in globals():
        return bool(globals()["remote_only"])
    return bool(WebRenderConfig.remote_only)


class LazyWebRender:
    """网页渲染器单例的按需代理，在首次访问成员时按当前配置实例化。"""

    # 避免在导入阶段冻结配置或提前创建渲染对象。
    # 属性赋值与删除保留在代理自身字典中，确保测试替换属性后可完整还原底层实例与已设置的模拟对象。

    def __init__(self) -> None:
        self._instance: WebRender | None = None

    def _get_instance(self) -> WebRender:
        instance = self._instance
        if instance is None:
            instance = WebRender(
                debug=False,
                remote_webrender_url=_remote_web_render_url(),
                remote_only=_remote_only(),
                export_logs=True,
                logs_path=str(logs_path),
                headless=WebRenderConfig.headless,
            )
            self._instance = instance
        return instance

    def _reset(self) -> None:
        self._instance = None

    def __getattr__(self, name: str):
        return getattr(self._get_instance(), name)


web_render = LazyWebRender()


async def init_web_render():
    """初始化网页渲染器。"""
    if not _enable_web_render():
        Logger.info("WebRender is disabled in the configuration.")
        return False

    # remote_only 的所有操作（包括 status）均通过依赖库转发至远端。此时启动本机
    # Playwright 不仅违背配置，还会导致无浏览器环境中的可用远端服务被误判定为不可用。
    if _remote_only():
        return await check_web_render_status()

    executable = _browser_executable_path()
    initialized = await web_render.browser_init(
        browser_type=_web_render_browser(),
        executable_path=Path(executable) if executable else None,
    )
    return bool(initialized) and await check_web_render_status()


async def check_web_render_status() -> bool:
    """检查当前配置所选 WebRender 后端是否可用。"""
    if not _enable_web_render():
        return False
    status = await web_render.status()
    return isinstance(status, dict) and bool(status.get("browser_initialized"))


async def close_web_render():
    """关闭网页渲染器。"""
    if not _enable_web_render():
        return False
    if _remote_only():
        Logger.info("Remote-only WebRender does not own a local browser to close.")
        return True
    return await web_render.browser_close()


def __getattr__(name: str):
    if name == "enable_web_render":
        return bool(WebRenderConfig.enable)
    if name == "remote_web_render_url":
        return format_url(WebRenderConfig.remote_web_render_url)
    if name == "web_render_browser":
        return WebRenderConfig.browser_type
    if name == "browser_executable_path":
        return WebRenderConfig.browser_executable_path
    if name == "remote_only":
        return bool(WebRenderConfig.remote_only)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "web_render",
    "init_web_render",
    "check_web_render_status",
    "close_web_render",
    "ElementScreenshotOptions",
    "PageScreenshotOptions",
    "SourceOptions",
    "StatusOptions",
    "SectionScreenshotOptions",
    "LegacyScreenshotOptions",
    "RawOptions",
    "ReplaceElementScreenshotOptions",
]
