"""出站网络请求使用的代理与 TLS 校验设置。"""

from typing import TYPE_CHECKING

from akaribot.core.config.core import CoreConfig, CoreSecretConfig

if TYPE_CHECKING:
    proxy: str | None
    ssl_verify: bool


def get_proxy() -> str | None:
    """读取当前配置的出站代理地址，未填写时返回 ``None`` 表示直接连接。"""
    return CoreSecretConfig.proxy or None


def get_ssl_verify() -> bool:
    """读取当前配置的出站 TLS 证书校验开关。"""
    return not CoreConfig.proxy_disable_ssl


def __getattr__(name: str):
    if name == "proxy":
        return get_proxy()
    if name == "ssl_verify":
        return get_ssl_verify()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = ["get_proxy", "get_ssl_verify", "proxy", "ssl_verify"]
