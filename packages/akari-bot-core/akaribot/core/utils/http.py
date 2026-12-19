"""基于 `httpx` 的网络请求工具，供机器人向外部网站发送请求。"""

import asyncio
import ipaddress
import re
import socket
import urllib.parse
import uuid
from collections.abc import Awaitable, Callable, Iterable
from functools import lru_cache
from http.cookies import SimpleCookie
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import filetype as ft
import httpcore
import httpx
from aiofile import async_open
from tenacity import retry, retry_if_not_exception_type, stop_after_attempt, wait_fixed

from akaribot.core.config.base import CoreConfig
from akaribot.core.config.network import get_proxy, get_ssl_verify
from akaribot.core.constants.exceptions import ExternalException
from akaribot.core.constants.path import cache_path
from akaribot.core.constants.info import Info
from akaribot.core.logger import Logger

if TYPE_CHECKING:
    proxy: str | None
    ssl_verify: bool
    debug: bool
    repo_url: str


def _get_proxy() -> str | None:
    if "proxy" in globals():
        return globals()["proxy"]
    return get_proxy()


def _get_ssl_verify() -> bool:
    if "ssl_verify" in globals():
        return bool(globals()["ssl_verify"])
    return get_ssl_verify()


def _get_debug() -> bool:
    if "debug" in globals():
        return bool(globals()["debug"])
    return bool(getattr(CoreConfig, "debug", False))


def _get_repo_url() -> str:
    if "repo_url" in globals():
        return str(globals()["repo_url"])
    return str(getattr(CoreConfig, "repo_url", ""))


def _parse_cookies(raw_cookies: Any) -> dict[str, str]:
    ck = SimpleCookie()
    ck.load(raw_cookies)
    return {key: morsel.value for key, morsel in ck.items()}


url_pattern = re.compile(
    r"\b(?:http[s]?:\/\/)?(?:[a-zA-Z0-9\-\:_@]+\.)+[a-zA-Z]{2,}(?:\/[a-zA-Z0-9-._~:\/?#[\]@!$&\'()*+,;=%]*)?\b"
)


# RFC 6052 Well-Known NAT64 前缀，低 32 位嵌入目标 IPv4 地址。
_NAT64_WELL_KNOWN_PREFIX = ipaddress.IPv6Network("64:ff9b::/96")
# 仅允许常规网页请求协议，防止向非 HTTP 协议转发。
_ALLOWED_SCHEMES = frozenset({"http", "https"})
# 保留原始 AsyncClient 类型引用，避免测试替换 httpx.AsyncClient 为工厂函数时影响类型判断。
_ASYNC_CLIENT_CLS = httpx.AsyncClient

type _IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network


class PrivateIPBlockedError(ValueError):
    """目标地址不符合公网单播要求或协议不受允许时抛出的校验异常。"""


@lru_cache(maxsize=16)
def _parse_allowlist(
    raw_entries: tuple[str, ...],
) -> tuple[tuple[_IPNetwork, ...], tuple[str, ...], tuple[str, ...]]:
    networks: list[_IPNetwork] = []
    hosts: list[str] = []
    suffixes: list[str] = []
    for item in raw_entries:
        entry = item.strip()
        if not entry:
            continue
        try:
            networks.append(ipaddress.ip_network(entry, strict=False))
            continue
        except ValueError:
            pass
        # 包含斜杠但无法解析为网段的条目直接跳过，避免误匹配域名。
        if "/" in entry:
            continue
        lowered = entry.rstrip(".").lower()
        if lowered.startswith("*.") and len(lowered) > 2:
            suffixes.append(lowered[1:])
        elif lowered:
            hosts.append(lowered)
    return tuple(networks), tuple(hosts), tuple(suffixes)


def _get_private_ip_allowlist() -> tuple[tuple[_IPNetwork, ...], tuple[str, ...], tuple[str, ...]]:
    raw = getattr(CoreConfig, "private_ip_allowlist", None)
    if not raw or isinstance(raw, (str, bytes)):
        return (), (), ()
    normalized = tuple(str(item) for item in raw if item is not None)
    return _parse_allowlist(normalized)


def _is_hostname_allowlisted(hostname: str, allowed_hosts: tuple[str, ...], allowed_suffixes: tuple[str, ...]) -> bool:
    normalized = hostname.strip("[]").rstrip(".").lower()
    if not normalized:
        return False
    if normalized in allowed_hosts:
        return True
    return any(normalized.endswith(suffix) and len(normalized) > len(suffix) for suffix in allowed_suffixes)


async def _resolve_hostname(hostname: str, port: int) -> list[str]:
    loop = asyncio.get_running_loop()
    addr_info = await loop.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(cast(str, entry[4][0]) for entry in addr_info))


def _unwrap_ipv4(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    if not isinstance(ip, ipaddress.IPv6Address):
        return None
    if ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    if ip in _NAT64_WELL_KNOWN_PREFIX:
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return None


def _is_global_unicast_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    embedded = _unwrap_ipv4(ip)
    if embedded is not None:
        ip = embedded
    return (
        ip.is_global
        and not ip.is_multicast
        and not ip.is_reserved
        and not ip.is_private
        and not ip.is_loopback
        and not ip.is_link_local
        and not ip.is_unspecified
    )


def _is_global_unicast(address: str) -> bool:
    if "%" in address:
        return False
    return _is_global_unicast_ip(ipaddress.ip_address(address))


def _is_address_allowed(address: str, allowed_networks: tuple[_IPNetwork, ...]) -> bool:
    if "%" in address:
        return False
    ip = ipaddress.ip_address(address)
    if _is_global_unicast_ip(ip):
        return True
    embedded = _unwrap_ipv4(ip)
    for network in allowed_networks:
        if ip.version == network.version and ip in network:
            return True
        if embedded is not None and network.version == 4 and embedded in network:
            return True
    return False


def _validate_url_basics(url: str) -> tuple[str, int]:
    parsed_url = urllib.parse.urlparse(url)
    scheme = (parsed_url.scheme or "").lower()
    if scheme not in _ALLOWED_SCHEMES:
        raise PrivateIPBlockedError(f"Unsupported URL scheme for external request: {scheme or '<empty>'}")
    hostname = parsed_url.hostname
    if not hostname:
        raise PrivateIPBlockedError(f"Unable to determine hostname from URL: {url}")
    if "%" in hostname:
        raise PrivateIPBlockedError(f"Scoped or percent-encoded hostname is not allowed: {hostname}")
    port = parsed_url.port or (443 if scheme == "https" else 80)
    return hostname, port


async def _resolve_and_validate_host(hostname: str, port: int) -> list[str]:
    clean_host = hostname.strip("[]")
    if "%" in clean_host:
        raise PrivateIPBlockedError(f"Scoped or percent-encoded hostname is not allowed: {hostname}")

    allowed_networks, allowed_hosts, allowed_suffixes = _get_private_ip_allowlist()
    allowlisted_host = _is_hostname_allowlisted(clean_host, allowed_hosts, allowed_suffixes)

    try:
        literal_ip = ipaddress.ip_address(clean_host)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        address = str(literal_ip)
        if not allowlisted_host and not _is_address_allowed(address, allowed_networks):
            raise PrivateIPBlockedError(
                f"Attempt of requesting non-public IP addresses is not allowed, requesting {hostname} ({address})."
            )
        return [address]

    addresses = list(await _resolve_hostname(clean_host, port))
    if not addresses:
        raise ValueError(f"Unable to resolve hostname to any IP address: {hostname}")

    if not allowlisted_host:
        for address in addresses:
            if not _is_address_allowed(address, allowed_networks):
                raise PrivateIPBlockedError(
                    f"Attempt of requesting non-public IP addresses is not allowed, requesting {hostname} ({address})."
                )
    return addresses


async def private_ip_check(url: str) -> None:
    """检查 URL 是否使用受支持协议，且仅解析至公网单播或白名单允许的 IP 地址。

    :param url: 需要检查的 URL。
    :raises PrivateIPBlockedError: 协议不受允许、无有效主机名，或解析结果为未放行的非公网地址。
    :raises ValueError: 域名未解析出任何 IP 地址。
    """
    hostname, port = _validate_url_basics(url)
    await _resolve_and_validate_host(hostname, port)


# 在 TCP 建立连接阶段执行单次 DNS 解析、公网地址校验与目标 IP 绑定，消除 DNS 重绑定引发的并发竞争。
class _PublicOnlyNetworkBackend(httpcore.AsyncNetworkBackend):
    def __init__(self, inner: httpcore.AsyncNetworkBackend) -> None:
        self._inner = inner

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        validated_ips = await _resolve_and_validate_host(host, port)
        last_error: Exception | None = None
        for ip in validated_ips:
            try:
                return await self._inner.connect_tcp(
                    host=ip,
                    port=port,
                    timeout=timeout,
                    local_address=local_address,
                    socket_options=socket_options,
                )
            except (httpcore.ConnectError, httpcore.ConnectTimeout) as exc:
                last_error = exc
        if last_error is not None:
            raise last_error
        raise httpcore.ConnectError(f"Failed to connect to validated addresses for {host}:{port}")

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        raise PrivateIPBlockedError(f"Unix domain socket connections are not allowed: {path}")

    async def sleep(self, seconds: float) -> None:
        await self._inner.sleep(seconds)


def _transport_uses_pinned_backend(transport: Any) -> bool:
    pool = getattr(transport, "_pool", None)
    return isinstance(getattr(pool, "_network_backend", None), _PublicOnlyNetworkBackend)


def _install_pinned_backend(transport: Any) -> None:
    if not isinstance(transport, httpx.AsyncHTTPTransport):
        return
    pool = getattr(transport, "_pool", None)
    # 仅包裹直接连接所用的连接池。代理连接池需要连接本机或内网代理端口，因此保留原始网络后端。
    if type(pool) is not httpcore.AsyncConnectionPool:
        return
    backend = getattr(pool, "_network_backend", None)
    if backend is None or isinstance(backend, _PublicOnlyNetworkBackend):
        return
    pool._network_backend = _PublicOnlyNetworkBackend(backend)


async def _validate_public_request(request: httpx.Request) -> None:
    await private_ip_check(str(request.url))


def attach_public_ip_guard(
    client: httpx.AsyncClient,
    *,
    allow_private_ip: bool = False,
    check_fn: Callable[[str], Awaitable[None]] | None = None,
) -> httpx.AsyncClient:
    """为异步 HTTP 客户端挂载公网地址校验与直接连接时的 IP 绑定保护。

    :param client: 待加固的 ``httpx.AsyncClient`` 实例。
    :param allow_private_ip: 是否对当前客户端明确放行内网地址。
    :param check_fn: 非直接连接或测试传输层所使用的异步地址校验函数，默认为 :func:`private_ip_check`。
    :return: 原客户端实例。
    """
    if allow_private_ip or getattr(CoreConfig, "allow_request_private_ip", False):
        return client
    if not isinstance(client, _ASYNC_CLIENT_CLS):
        return client
    if getattr(client, "_akari_public_ip_guarded", False):
        return client

    _install_pinned_backend(getattr(client, "_transport", None))
    for mounted in getattr(client, "_mounts", {}).values():
        _install_pinned_backend(mounted)

    fallback_check = check_fn or private_ip_check

    async def _guard_request(request: httpx.Request) -> None:
        url = str(request.url)
        hostname, _ = _validate_url_basics(url)
        transport = client._transport_for_url(request.url)
        if _transport_uses_pinned_backend(transport):
            # 直接连接的传输层已安装单次解析 IP 绑定后端，此处仅提前拦截字面量 IP，避免重复 DNS 解析。
            clean_host = hostname.strip("[]")
            try:
                ipaddress.ip_address(clean_host)
            except ValueError:
                return
            allowed_networks, allowed_hosts, allowed_suffixes = _get_private_ip_allowlist()
            if not _is_hostname_allowlisted(clean_host, allowed_hosts, allowed_suffixes) and not _is_address_allowed(
                clean_host, allowed_networks
            ):
                raise PrivateIPBlockedError(
                    f"Attempt of requesting non-public IP addresses is not allowed, requesting {hostname} ({clean_host})."
                )
            return
        await fallback_check(url)

    client.event_hooks["request"].append(_guard_request)
    setattr(client, "_akari_public_ip_guarded", True)
    return client


async def request_url(
    url: str,
    method: str,
    data: Any = None,
    status_code: int | None = 200,
    headers: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    fmt: str | None = None,
    timeout: float | None = 20,
    attempt: int = 3,
    request_private_ip: bool = False,
    logging_err_resp: bool = True,
    cookies: dict[str, Any] | None = None,
) -> Any:
    """请求指定 URL 的内容。

    :param method: HTTP 方法（GET, POST, PATCH, PUT, DELETE）。
    :param url: 请求的 URL。
    :param data: 请求数据（适用于 POST, PATCH, PUT）。
    :param status_code: 预期的 HTTP 状态码，若不符则抛出 ValueError。
    :param headers: 请求时使用的 HTTP 头。
    :param params: 请求时使用的参数。
    :param fmt: 指定返回的格式。
    :param timeout: 超时时间。
    :param attempt: 指定请求尝试次数。
    :param request_private_ip: 是否允许请求私有 IP。
    :param logging_err_resp: 是否记录错误响应。
    :param cookies: 使用的 cookies。
    :return: 响应结果。
    :raises ValueError: 响应不符合预期状态码、格式或内部校验规则。
    :raises ExternalException: 外部服务器返回服务端错误或请求超时。
    """
    if not headers:
        headers = {}
    if "User-Agent" not in headers:
        headers["User-Agent"] = f"AkariBot/1.0 (+{_get_repo_url()})"

    # 启用 HTTPMock 时优先返回录制的模拟响应，跳过真实网络请求。
    if Info.http_mock_enabled:
        from akaribot.testing.mock.http import HTTPMock

        mock_resp = HTTPMock.get_response(url, method=method, data=data)
        if mock_resp is not None:
            if status_code and mock_resp.status_code != status_code:
                error_fmt = (
                    f"{str(mock_resp.status_code)}[KE:Image,path=https://http.cat/{str(mock_resp.status_code)}.jpg]"
                )
                if mock_resp.status_code == 429 or 500 <= mock_resp.status_code < 600:
                    raise ExternalException(error_fmt)
                raise ValueError(error_fmt)
            if fmt:
                if hasattr(mock_resp, fmt):
                    attr = getattr(mock_resp, fmt)
                    if callable(attr):
                        return attr()
                    return attr
                raise ValueError(f"No such method: {fmt}")
            return mock_resp.text
        if Info.http_mock_strict:
            raise ExternalException(f"No HTTP fixture recorded for [{method}] {url}")

    @retry(
        stop=stop_after_attempt(attempt),
        wait=wait_fixed(3),
        retry=retry_if_not_exception_type(PrivateIPBlockedError),
        reraise=True,
    )
    async def _request():
        Logger.debug(f"[{method}] {url}")

        async with httpx.AsyncClient(
            headers=headers, proxy=_get_proxy(), verify=_get_ssl_verify() and not _get_debug()
        ) as client:
            attach_public_ip_guard(client, allow_private_ip=request_private_ip)
            if cookies:
                cookies_dict = await asyncio.to_thread(_parse_cookies, cookies)
                client.cookies.update(cookies_dict)
                Logger.debug(f"Using cookies: {cookies_dict}")
            try:
                resp = await client.request(
                    method=method,
                    url=url,
                    data=data,
                    params=params,
                    headers=headers,
                    timeout=timeout,
                    follow_redirects=True,
                )
                Logger.debug(f"[{resp.status_code}] {url}")
                Logger.trace(resp.text)
                if status_code and resp.status_code != status_code:
                    if logging_err_resp:
                        Logger.error(resp.text)
                    error_fmt = f"{str(resp.status_code)}[KE:Image,path=https://http.cat/{str(resp.status_code)}.jpg]"
                    if resp.status_code == 429 or 500 <= resp.status_code < 600:
                        raise ExternalException(error_fmt)
                    raise ValueError(error_fmt)
                if fmt:
                    if hasattr(resp, fmt):
                        attr = getattr(resp, fmt)
                        if callable(attr):
                            return attr()
                        return attr
                    raise ValueError(f"No such method: {fmt}")
                return resp.text
            except (httpx.ConnectError, httpx.TimeoutException):
                raise ExternalException("{I18N:error.http.timeout}")
            except socket.gaierror as e:
                raise ExternalException(f"{{I18N:error.http.dns_failed}}{e}") from e
            except Exception as e:
                if logging_err_resp:
                    Logger.error(f"Error while requesting {url}: {e}")
                if re.match(r"^(429|5\d{2})", str(e)):
                    raise ExternalException(e)
                raise e

    return await _request()


async def get_url(
    url: str,
    status_code: int | None = 200,
    headers: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    fmt: str | None = None,
    timeout: float | None = 20,
    attempt: int = 3,
    request_private_ip: bool = False,
    logging_err_resp: bool = True,
    cookies: dict[str, Any] | None = None,
) -> Any:
    """发送 GET 请求。

    :param url: 需要请求的 URL。
    :param status_code: 预期的 HTTP 状态码，若不符则抛出 ValueError。
    :param headers: 请求时使用的 HTTP 头。
    :param params: 请求时使用的参数。
    :param fmt: 指定返回的格式。
    :param timeout: 超时时间。
    :param attempt: 指定请求尝试次数。
    :param request_private_ip: 是否允许请求私有 IP。
    :param logging_err_resp: 是否记录错误响应。
    :param cookies: 使用的 cookies。
    :return: 响应结果。
    :raises ValueError: 响应不符合预期状态码、格式或内部校验规则。
    :raises ExternalException: 外部服务器返回服务端错误或请求超时。
    """

    return await request_url(
        method="GET",
        url=url,
        status_code=status_code,
        headers=headers,
        params=params,
        fmt=fmt,
        timeout=timeout,
        attempt=attempt,
        request_private_ip=request_private_ip,
        logging_err_resp=logging_err_resp,
        cookies=cookies,
    )


async def post_url(
    url: str,
    data: Any = None,
    status_code: int | None = 200,
    headers: dict[str, Any] | None = None,
    fmt: str | None = None,
    timeout: float | None = 20,
    attempt: int = 3,
    request_private_ip: bool = False,
    logging_err_resp: bool = True,
    cookies: dict[str, Any] | None = None,
) -> Any:
    """发送 POST 请求。

    :param url: 需要请求的 URL。
    :param data: 需要发送的数据。
    :param status_code: 预期的 HTTP 状态码，若不符则抛出 ValueError。
    :param headers: 请求时使用的 HTTP 头。
    :param fmt: 指定返回的格式。
    :param timeout: 超时时间。
    :param attempt: 指定请求尝试次数。
    :param request_private_ip: 是否允许请求私有 IP。
    :param logging_err_resp: 是否记录错误响应。
    :param cookies: 使用的 cookies。
    :return: 响应结果。
    :raises ValueError: 响应不符合预期状态码、格式或内部校验规则。
    :raises ExternalException: 外部服务器返回服务端错误或请求超时。
    """

    return await request_url(
        method="POST",
        url=url,
        data=data,
        status_code=status_code,
        headers=headers,
        fmt=fmt,
        timeout=timeout,
        attempt=attempt,
        request_private_ip=request_private_ip,
        logging_err_resp=logging_err_resp,
        cookies=cookies,
    )


async def patch_url(
    url: str,
    data: Any = None,
    status_code: int | None = 200,
    headers: dict[str, Any] | None = None,
    fmt: str | None = None,
    timeout: float | None = 20,
    attempt: int = 3,
    request_private_ip: bool = False,
    logging_err_resp: bool = True,
    cookies: dict[str, Any] | None = None,
) -> Any:
    """发送 PATCH 请求。

    :param url: 需要请求的 URL。
    :param data: 需要发送的数据。
    :param status_code: 预期的 HTTP 状态码，若不符则抛出 ValueError。
    :param headers: 请求时使用的 HTTP 头。
    :param fmt: 指定返回的格式。
    :param timeout: 超时时间。
    :param attempt: 指定请求尝试次数。
    :param request_private_ip: 是否允许请求私有 IP。
    :param logging_err_resp: 是否记录错误响应。
    :param cookies: 使用的 cookies。
    :return: 响应结果。
    :raises ValueError: 响应不符合预期状态码、格式或内部校验规则。
    :raises ExternalException: 外部服务器返回服务端错误或请求超时。
    """

    return await request_url(
        method="PATCH",
        url=url,
        data=data,
        status_code=status_code,
        headers=headers,
        fmt=fmt,
        timeout=timeout,
        attempt=attempt,
        request_private_ip=request_private_ip,
        logging_err_resp=logging_err_resp,
        cookies=cookies,
    )


async def put_url(
    url: str,
    data: Any = None,
    status_code: int | None = 200,
    headers: dict[str, Any] | None = None,
    fmt: str | None = None,
    timeout: float | None = 20,
    attempt: int = 3,
    request_private_ip: bool = False,
    logging_err_resp: bool = True,
    cookies: dict[str, Any] | None = None,
) -> Any:
    """发送 PUT 请求。

    :param url: 需要请求的 URL。
    :param data: 需要发送的数据。
    :param status_code: 预期的 HTTP 状态码，若不符则抛出 ValueError。
    :param headers: 请求时使用的 HTTP 头。
    :param fmt: 指定返回的格式。
    :param timeout: 超时时间。
    :param attempt: 指定请求尝试次数。
    :param request_private_ip: 是否允许请求私有 IP。
    :param logging_err_resp: 是否记录错误响应。
    :param cookies: 使用的 cookies。
    :return: 响应结果。
    :raises ValueError: 响应不符合预期状态码、格式或内部校验规则。
    :raises ExternalException: 外部服务器返回服务端错误或请求超时。
    """

    return await request_url(
        method="PUT",
        url=url,
        data=data,
        status_code=status_code,
        headers=headers,
        fmt=fmt,
        timeout=timeout,
        attempt=attempt,
        request_private_ip=request_private_ip,
        logging_err_resp=logging_err_resp,
        cookies=cookies,
    )


async def delete_url(
    url: str,
    status_code: int | None = 200,
    headers: dict[str, Any] | None = None,
    fmt: str | None = None,
    timeout: float | None = 20,
    attempt: int = 3,
    request_private_ip: bool = False,
    logging_err_resp: bool = True,
    cookies: dict[str, Any] | None = None,
) -> Any:
    """发送 DELETE 请求。

    :param url: 需要请求的 URL。
    :param status_code: 预期的 HTTP 状态码，若不符则抛出 ValueError。
    :param headers: 请求时使用的 HTTP 头。
    :param fmt: 指定返回的格式。
    :param timeout: 超时时间。
    :param attempt: 指定请求尝试次数。
    :param request_private_ip: 是否允许请求私有 IP。
    :param logging_err_resp: 是否记录错误响应。
    :param cookies: 使用的 cookies。
    :return: 响应结果。
    :raises ValueError: 响应不符合预期状态码、格式或内部校验规则。
    :raises ExternalException: 外部服务器返回服务端错误或请求超时。
    """

    return await request_url(
        method="DELETE",
        url=url,
        status_code=status_code,
        headers=headers,
        fmt=fmt,
        timeout=timeout,
        attempt=attempt,
        request_private_ip=request_private_ip,
        logging_err_resp=logging_err_resp,
        cookies=cookies,
    )


async def download(
    url: str,
    filename: str | None = None,
    path: str | Path | None = None,
    method: str = "GET",
    status_code: int | None = 200,
    post_data: Any = None,
    headers: dict[str, Any] | None = None,
    timeout: float | None = 20,
    attempt: int = 3,
    request_private_ip: bool = False,
    logging_err_resp: bool = True,
) -> Path | None:
    """下载指定 URL 的内容，并保存到指定目录。

    :param url: 需要请求的 URL。
    :param filename: 指定保存的文件名，默认为随机文件名。
    :param path: 指定目录，默认为缓存目录。
    :param status_code: 预期的 HTTP 状态码，若不符则抛出 ValueError。
    :param method: 指定请求方式。
    :param post_data: 如果指定请求方式为 POST，需要传入的数据。
    :param headers: 请求时使用的 HTTP 头。
    :param timeout: 超时时间。
    :param attempt: 指定请求尝试次数。
    :param request_private_ip: 是否允许请求私有 IP。
    :param logging_err_resp: 是否记录错误响应。
    :return: 已保存文件的路径，获取失败时返回 ``None``。
    :raises ValueError: 响应不符合预期状态码、格式或内部校验规则。
    :raises ExternalException: 外部服务器返回服务端错误或请求超时。
    """

    data = await request_url(
        method=method,
        url=url,
        data=post_data,
        status_code=status_code,
        headers=headers,
        fmt="read",
        timeout=timeout,
        attempt=attempt,
        request_private_ip=request_private_ip,
        logging_err_resp=logging_err_resp,
    )

    if data:
        if not filename:
            try:
                ftt = ft.match(data).extension
            except AttributeError:
                ftt = "txt"
            filename = f"{str(uuid.uuid4())}.{ftt}"
        if not path:
            path = cache_path
        path = Path(path) / filename
        async with async_open(path, "wb+") as file:
            await file.write(data)
            return path
    else:
        return None


def __getattr__(name: str):
    if name == "proxy":
        return get_proxy()
    if name == "ssl_verify":
        return get_ssl_verify()
    if name == "debug":
        return bool(getattr(CoreConfig, "debug", False))
    if name == "repo_url":
        return str(getattr(CoreConfig, "repo_url", ""))
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "PrivateIPBlockedError",
    "attach_public_ip_guard",
    "delete_url",
    "download",
    "get_url",
    "patch_url",
    "post_url",
    "private_ip_check",
    "put_url",
    "request_url",
    "url_pattern",
]
