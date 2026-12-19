"""图片消息元素的按需媒体 I/O 辅助模块。

将 httpx、Pillow、filetype 与 tenacity 等重型依赖隔离在调用阶段加载，避免导入消息元素定义时产生启动开销。
"""

from __future__ import annotations

import asyncio
import base64
import mimetypes
import random
from pathlib import Path
from typing import Any

from akaribot.core.logger import Logger
from akaribot.core.utils.cache import random_cache_path


def _pil_image():
    from PIL import Image as PILImage

    return PILImage


def _filetype():
    from filetype import filetype

    return filetype


def save_pil_image(image: Any) -> str | None:
    """若输入为 PIL 图片对象则保存至本机缓存并返回路径字符串，否则返回 None。"""
    pil_image = _pil_image()
    if not isinstance(image, pil_image.Image):
        return None
    image_format = (image.format or "PNG").upper()
    extension = {
        "JPEG": "jpg",
        "JPEG2000": "jp2",
    }.get(image_format, image_format.lower())
    save = random_cache_path(extension)
    image.save(save, format=image_format)
    return str(save)


def save_base64_image(raw_path: str) -> Path | None:
    """解码 Base64 图片字符串并保存至本机缓存，格式无法识别时返回 None。"""
    extension = None
    if raw_path.startswith("base64://"):
        img_data = base64.b64decode(raw_path[len("base64://") :])
    elif raw_path.startswith("data:"):
        metadata, encoded_img = raw_path.split(",", 1)
        img_data = base64.b64decode(encoded_img)
        mime_type = metadata[len("data:") :].split(";", 1)[0]
        extension = (mimetypes.guess_extension(mime_type, strict=False) or "").lstrip(".")
    else:
        Logger.error("Cannot match format for Base64 image data.")
        return None

    if not img_data:
        return None
    detected = _filetype().match(img_data)
    extension = detected.extension if detected else extension or "png"
    save = random_cache_path(extension)
    save.write_bytes(img_data)
    return save


async def download_image(url: str, headers: dict[str, Any] | None = None) -> Path:
    """从网络下载图片并按格式识别结果写入本机缓存。

    :param url: 图片地址。
    :param headers: 可选的请求标头。
    :return: 本机缓存文件的 Path 对象。
    :raises ValueError: 下载所得内容并非已识别的图片文件。
    :raises httpx.HTTPStatusError: 响应状态码异常。
    """
    import httpx
    from tenacity import retry, retry_if_not_exception_type, stop_after_attempt

    from akaribot.core.config.network import get_proxy, get_ssl_verify
    from akaribot.core.utils.http import PrivateIPBlockedError, attach_public_ip_guard

    filetype_mod = _filetype()

    @retry(
        stop=stop_after_attempt(3),
        retry=retry_if_not_exception_type(PrivateIPBlockedError),
        reraise=True,
    )
    async def _fetch() -> Path:
        async with httpx.AsyncClient(proxy=get_proxy(), verify=get_ssl_verify()) as client:
            attach_public_ip_guard(client)
            resp = await client.get(url, timeout=20.0, headers=headers)
            resp.raise_for_status()
            raw = resp.content
            # 自动识别图片格式，识别失败时抛出异常以避免将 JS、HTML 等非图片内容写入缓存。
            kind = filetype_mod.match(raw)
            if not kind:
                raise ValueError(f"Content fetched from {url} is not a recognized image file.")
            img_path = random_cache_path(kind.extension)
            await asyncio.to_thread(img_path.write_bytes, raw)
            return img_path

    return await _fetch()


def open_pil_image(file_path: str):
    """从本机路径打开 PIL 图片对象。"""
    return _pil_image().open(file_path)


def get_image_size(file_path: str) -> tuple[int, int]:
    """读取本机图片的宽度与高度。"""
    with _pil_image().open(file_path) as image:
        return image.size


def add_random_noise_to_file(file_path: str) -> str:
    """为本机图片叠加随机噪点并保存为新的 PNG 缓存文件。"""
    pil_image = _pil_image()
    with pil_image.open(file_path) as src:
        image = src.convert("RGBA")
    try:
        noise_image = pil_image.new("RGBA", (50, 50))
        for i in range(50):
            for j in range(50):
                noise_image.putpixel((i, j), (i, j, i, random.randint(0, 1)))
        image.alpha_composite(noise_image)
        save = f"{random_cache_path()}.png"
        image.save(save)
        return save
    finally:
        image.close()


__all__ = [
    "add_random_noise_to_file",
    "download_image",
    "get_image_size",
    "open_pil_image",
    "save_base64_image",
    "save_pil_image",
]
