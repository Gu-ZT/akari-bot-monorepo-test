"""适配器作者的公开接口。

收录平台适配器专用的内部工具，独立于模块公开接口。模块包导入该模块通常意味着其承担了本应由适配器处理的职责。

模块公开接口参见 :mod:`akaribot.core.api`。
两者共享的名称（``Bot``、``SessionInfo``、消息元素等）仅在 :mod:`akaribot.core.api` 导出，适配器同时依赖 2 个公开接口模块。

全部导出名称由 ``__getattr__`` 在首次访问时按需导入并缓存。``akaribot.core.utils.s3`` 依赖可选依赖组 ``s3``，仅在访问对应名称时检查并抛出依赖缺失异常。
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

# 适配器接口导出的全部名称，新增导出需要同时更新 `__all__` 与 `LAZY_MODULES`。
__all__ = [
    "BUTTON_TOKEN_PREFIX",
    "BotState",
    "ButtonConsumeResult",
    "ButtonConsumeStatus",
    "ButtonState",
    "ContextManager",
    "Features",
    "Paths",
    "PlatformAPI",
    "RegisteredButton",
    "S3Storage",
    "S3StorageAPI",
    "Temp",
    "WebRenderConfig",
    "assets_path",
    "cache_path",
    "check_queue",
    "client_cleanup",
    "client_init",
    "compress_audio_video",
    "compress_image",
    "compress_media_chain",
    "config_path",
    "consume_button",
    "data_path",
    "format_url",
    "image_split",
    "logs_path",
    "modules_path",
    "normalize_button_payload",
    "register_button_rows",
    "resolve_media_base64",
    "resolve_media_path",
]

if TYPE_CHECKING:
    # 独立于配置系统的符号，包括能力声明、机器人状态与进程内临时存储。
    from akaribot.core.builtins.session.bot_state import BotState
    from akaribot.core.builtins.session.features import Features
    from akaribot.core.builtins.temp import Temp

    # 会话接口约定，供适配器实现 ContextManager 并据此注册自身能力。
    from akaribot.core.builtins.session.context import ContextManager

    # 客户端生命周期，供适配器启动与退出时初始化、清理平台资源。
    from akaribot.core.client.init import check_queue, client_cleanup, client_init

    # 实例路径与 WebRender 配置，供本机状态持久化与管理面板适配器访问。
    from akaribot.core.config import format_url
    from akaribot.core.config.webrender import WebRenderConfig
    from akaribot.core.constants.path import (
        assets_path,
        cache_path,
        config_path,
        data_path,
        logs_path,
        modules_path,
    )
    from akaribot.core.paths import Paths

    # 队列接口约定，供适配器实现 PlatformAPI 以支持服务端跨进程调用平台操作。
    from akaribot.core.queue.contracts import PlatformAPI

    # 按钮与媒体，包括平台按钮注册、媒体压缩与长图切分。
    from akaribot.core.services.button_runtime import (
        BUTTON_TOKEN_PREFIX,
        ButtonConsumeResult,
        ButtonConsumeStatus,
        ButtonState,
        RegisteredButton,
        consume_button,
        normalize_button_payload,
        register_button_rows,
    )
    from akaribot.core.services.image_split import image_split
    from akaribot.core.services.media import (
        compress_audio_video,
        compress_image,
        compress_media_chain,
        resolve_media_base64,
        resolve_media_path,
    )

    # 对象存储依赖可选依赖组 s3，放在导入块末尾，缺失时仅影响这 2 个名称。
    # `S3Storage` 为按 core 配置创建的单例，`S3StorageAPI` 供适配器自行创建客户端（缺少依赖时提供安装指引）。
    from akaribot.core.utils.s3 import S3Storage, S3StorageAPI
# 名称到来源模块的映射，运行时由 `__getattr__` 按需导入。
LAZY_MODULES: dict[str, tuple[str, ...]] = {
    "akaribot.core.builtins.session.bot_state": ("BotState",),
    "akaribot.core.builtins.session.context": ("ContextManager",),
    "akaribot.core.builtins.session.features": ("Features",),
    "akaribot.core.builtins.temp": ("Temp",),
    "akaribot.core.client.init": ("check_queue", "client_cleanup", "client_init"),
    "akaribot.core.config": ("format_url",),
    "akaribot.core.config.webrender": ("WebRenderConfig",),
    "akaribot.core.constants.path": (
        "assets_path",
        "cache_path",
        "config_path",
        "data_path",
        "logs_path",
        "modules_path",
    ),
    "akaribot.core.paths": ("Paths",),
    "akaribot.core.queue.contracts": ("PlatformAPI",),
    "akaribot.core.services.button_runtime": (
        "BUTTON_TOKEN_PREFIX",
        "ButtonConsumeResult",
        "ButtonConsumeStatus",
        "ButtonState",
        "RegisteredButton",
        "consume_button",
        "normalize_button_payload",
        "register_button_rows",
    ),
    "akaribot.core.services.image_split": ("image_split",),
    "akaribot.core.services.media": (
        "compress_audio_video",
        "compress_image",
        "compress_media_chain",
        "resolve_media_base64",
        "resolve_media_path",
    ),
    "akaribot.core.utils.s3": ("S3Storage", "S3StorageAPI"),
}

_LAZY_INDEX: dict[str, str] = {name: path for path, names in LAZY_MODULES.items() for name in names}


def __getattr__(name: str) -> Any:
    """按来源索引延迟导入单个适配器接口名称。

    导入失败时原样抛出来源异常，便于调用方定位真实原因。解析结果写回模块命名空间，后续访问直接命中缓存。

    :param name: 适配器接口名称。
    :return: 名称对应的对象。
    :raises AttributeError: 该名称不在适配器接口导出的清单中。
    """
    module_path = _LAZY_INDEX.get(name)
    if module_path is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(module_path), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    """返回适配器接口导出的全部名称。"""
    return sorted(__all__)
