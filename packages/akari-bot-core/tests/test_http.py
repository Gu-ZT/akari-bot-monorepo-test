"""akaribot.core.utils.http HTTP 工具单元测试（纯函数部分）。"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpcore
import httpx

from akaribot.testing import func_case, Tester


def _test_url_pattern_match():
    try:
        from akaribot.core.utils.http import url_pattern

        urls = [
            "https://example.com",
            "http://test.org/path",
            "https://api.example.com/v1/data?key=value",
        ]
        for url in urls:
            if not url_pattern.search(url):
                return False
        return True
    except Exception:
        return False


async def _test_private_ip_check_blocks_non_global():
    try:
        from akaribot.core.utils.http import private_ip_check

        non_global_ips = [
            "127.0.0.1",
            "10.0.0.1",
            "172.16.0.1",
            "172.20.0.1",
            "172.31.255.255",
            "192.168.1.1",
            "169.254.0.1",
            "198.18.0.1",
            "0.0.0.0",
            "::",
            "::1",
        ]
        for ip in non_global_ips:
            try:
                await private_ip_check(f"http://[{ip}]/" if ":" in ip else f"http://{ip}/")
                return False
            except ValueError:
                pass
        return True
    except Exception:
        return False


async def _test_private_ip_check_blocks_mapped_ipv6():
    try:
        from akaribot.core.utils.http import private_ip_check

        try:
            await private_ip_check("http://[::ffff:127.0.0.1]/")
            return False
        except ValueError:
            return True
    except Exception:
        return False


async def _test_private_ip_check_checks_all_dns_results():
    try:
        import akaribot.core.utils.http as http_module

        resolver = AsyncMock(return_value={"8.8.8.8", "127.0.0.1"})
        with patch.object(http_module, "_resolve_hostname", resolver):
            try:
                await http_module.private_ip_check("https://mixed.example/path")
                return False
            except ValueError:
                pass
        resolver.assert_awaited_once_with("mixed.example", 443)
        return True
    except Exception:
        return False


async def _test_private_ip_check_allows_global_dns_results():
    try:
        import akaribot.core.utils.http as http_module

        resolver = AsyncMock(return_value={"8.8.8.8", "2001:4860:4860::8888"})
        with patch.object(http_module, "_resolve_hostname", resolver):
            await http_module.private_ip_check("https://public.example/path")
        resolver.assert_awaited_once_with("public.example", 443)
        return True
    except Exception:
        return False


async def _test_private_ip_check_blocks_empty_dns_results():
    try:
        import akaribot.core.utils.http as http_module

        resolver = AsyncMock(return_value=set())
        with patch.object(http_module, "_resolve_hostname", resolver):
            try:
                await http_module.private_ip_check("https://empty.example/path")
                return False
            except ValueError:
                pass
        resolver.assert_awaited_once_with("empty.example", 443)
        return True
    except Exception:
        return False


async def _test_request_url_checks_redirect_before_sending():
    try:
        import akaribot.core.utils.http as http_module

        original_async_client = httpx.AsyncClient
        sent_urls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            sent_urls.append(str(request.url))
            if request.url.host == "public.example":
                return httpx.Response(302, headers={"Location": "http://private.example/secret"})
            return httpx.Response(200, text="private response must not be sent")

        transport = httpx.MockTransport(handler)

        def client_factory(*args, **kwargs):
            kwargs["transport"] = transport
            return original_async_client(*args, **kwargs)

        async def resolver(hostname: str, port: int) -> set[str]:
            del port
            return {"8.8.8.8"} if hostname == "public.example" else {"127.0.0.1"}

        with (
            patch.object(http_module, "CoreConfig", SimpleNamespace(allow_request_private_ip=False)),
            patch.object(http_module, "Info", SimpleNamespace(http_mock_enabled=False)),
            patch.object(http_module, "_resolve_hostname", resolver),
            patch.object(http_module.httpx, "AsyncClient", client_factory),
        ):
            try:
                await http_module.request_url("http://public.example/start", "GET", attempt=1)
                return False
            except ValueError:
                pass

        return sent_urls == ["http://public.example/start"]
    except Exception:
        return False


async def _test_request_url_private_ip_opt_outs():
    try:
        import akaribot.core.utils.http as http_module

        original_async_client = httpx.AsyncClient
        sent_urls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            sent_urls.append(str(request.url))
            return httpx.Response(200, text="ok")

        transport = httpx.MockTransport(handler)

        def client_factory(*args, **kwargs):
            kwargs["transport"] = transport
            return original_async_client(*args, **kwargs)

        with (
            patch.object(http_module, "Info", SimpleNamespace(http_mock_enabled=False)),
            patch.object(http_module.httpx, "AsyncClient", client_factory),
        ):
            with patch.object(http_module, "CoreConfig", SimpleNamespace(allow_request_private_ip=False)):
                result_by_request = await http_module.request_url(
                    "http://127.0.0.1/request", "GET", attempt=1, request_private_ip=True
                )
            with patch.object(http_module, "CoreConfig", SimpleNamespace(allow_request_private_ip=True)):
                result_by_config = await http_module.request_url("http://127.0.0.1/config", "GET", attempt=1)

        return result_by_request == "ok" and result_by_config == "ok" and len(sent_urls) == 2
    except Exception:
        return False


async def _test_request_url_follows_dynamic_config_and_offloads_cookies():
    import asyncio

    import akaribot.core.utils.http as http_module
    from akaribot.core.config.base import CoreConfig, CoreSecretConfig
    from akaribot.testing import mock_config

    captured_client: dict = {}
    captured_cookies: dict = {}
    offloaded: list[object] = []
    real_to_thread = asyncio.to_thread

    class FakeResponse:
        status_code = 200
        text = "ok"

    class FakeClient:
        def __init__(self, **kwargs):
            captured_client.update(kwargs)
            self.cookies = captured_cookies

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def request(self, **_kwargs):
            return FakeResponse()

    async def tracked_to_thread(func, *args, **kwargs):
        offloaded.append(func)
        return await real_to_thread(func, *args, **kwargs)

    with (
        mock_config(
            CoreConfig,
            repo_url="https://dynamic.example/repo",
            debug=True,
            proxy_disable_ssl=False,
            allow_request_private_ip=True,
        ),
        mock_config(CoreSecretConfig, proxy="http://127.0.0.1:7890"),
        patch.object(http_module, "Info", SimpleNamespace(http_mock_enabled=False)),
        patch.object(http_module.httpx, "AsyncClient", FakeClient),
        patch.object(http_module.asyncio, "to_thread", new=tracked_to_thread),
    ):
        result = await http_module.request_url(
            "http://127.0.0.1/dynamic",
            "GET",
            attempt=1,
            cookies="sid=abc; theme=dark",
        )

    return (
        result == "ok"
        and captured_client.get("proxy") == "http://127.0.0.1:7890"
        and captured_client.get("verify") is False
        and captured_client.get("headers", {}).get("User-Agent") == "AkariBot/1.0 (+https://dynamic.example/repo)"
        and captured_cookies == {"sid": "abc", "theme": "dark"}
        and http_module._parse_cookies in offloaded
    )


async def _test_private_ip_check_blocks_special_ipv6_and_cgnat():
    import akaribot.core.utils.http as http_module

    blocked_urls = [
        "http://[64:ff9b::127.0.0.1]/",
        "http://[64:ff9b::10.0.0.1]/",
        "http://[64:ff9b::169.254.169.254]/",
        "http://[::127.0.0.1]/",
        "http://100.64.0.1/",
        "http://100.100.100.200/",
        "http://[fe80::1%25en0]/",
        "http://[2001:4860:4860::8888%25en0]/",
    ]
    with patch.object(
        http_module, "CoreConfig", SimpleNamespace(allow_request_private_ip=False, private_ip_allowlist=[])
    ):
        for blocked in blocked_urls:
            try:
                await http_module.private_ip_check(blocked)
                return False
            except http_module.PrivateIPBlockedError:
                pass
        # NAT64 指向公网 IPv4 时允许放行，避免影响纯 IPv6 环境访问公网。
        await http_module.private_ip_check("http://[64:ff9b::8.8.8.8]/")
    return True


async def _test_private_ip_check_blocks_disallowed_schemes():
    import akaribot.core.utils.http as http_module

    for bad_url in ("ftp://8.8.8.8/", "file:///etc/passwd", "javascript:alert(1)", "gopher://8.8.8.8/"):
        try:
            await http_module.private_ip_check(bad_url)
            return False
        except http_module.PrivateIPBlockedError:
            pass
    return True


async def _test_private_ip_allowlist_rules():
    import akaribot.core.utils.http as http_module

    allowlist = ["10.0.0.5", "198.18.0.0/15", "192.168.1.0/24", "wiki.lan", "*.corp.lan"]

    async def resolver(hostname: str, port: int) -> list[str]:
        del port
        mapping = {
            "wiki.lan": ["10.9.9.9"],
            "a.corp.lan": ["172.16.0.9"],
            "x.y.corp.lan": ["127.0.0.1"],
            "corp.lan": ["172.16.0.9"],
            "evilcorp.lan": ["172.16.0.9"],
            "fakeip.example": ["198.18.2.213"],
        }
        return mapping.get(hostname, ["127.0.0.1"])

    with (
        patch.object(
            http_module,
            "CoreConfig",
            SimpleNamespace(allow_request_private_ip=False, private_ip_allowlist=allowlist),
        ),
        patch.object(http_module, "_resolve_hostname", resolver),
    ):
        for allowed in (
            "http://10.0.0.5/",
            "http://198.18.0.1/",
            "http://[::ffff:192.168.1.5]/",
            "http://wiki.lan/",
            "https://a.corp.lan/",
            "https://x.y.corp.lan/",
            "https://fakeip.example/",
        ):
            await http_module.private_ip_check(allowed)

        for blocked in (
            "http://10.0.0.6/",
            "http://192.168.2.1/",
            "http://corp.lan/",
            "http://evilcorp.lan/",
        ):
            try:
                await http_module.private_ip_check(blocked)
                return False
            except http_module.PrivateIPBlockedError:
                pass
    return True


async def _test_public_network_backend_pins_resolved_ip_and_blocks_rebinding():
    import akaribot.core.utils.http as http_module

    dialed_hosts: list[tuple[str, int]] = []
    sentinel_stream = object()

    class FakeBackend(httpcore.AsyncNetworkBackend):
        async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
            del timeout, local_address, socket_options
            dialed_hosts.append((host, port))
            if host == "93.184.216.34":
                raise httpcore.ConnectError("first ip unavailable")
            return sentinel_stream

        async def connect_unix_socket(self, path, timeout=None, socket_options=None):
            raise AssertionError(f"unix socket must not be reached: {path}")

        async def sleep(self, seconds):
            return None

    backend = http_module._PublicOnlyNetworkBackend(FakeBackend())

    # 仅执行 1 次域名解析，并将已校验通过的公网 IP 直接交由底层建立连接，支持多 IP 回退。
    resolver = AsyncMock(return_value=["93.184.216.34", "93.184.216.35"])
    with (
        patch.object(
            http_module, "CoreConfig", SimpleNamespace(allow_request_private_ip=False, private_ip_allowlist=[])
        ),
        patch.object(http_module, "_resolve_hostname", resolver),
    ):
        stream = await backend.connect_tcp("rebind.example", 443)
        if stream is not sentinel_stream:
            return False
        if resolver.await_count != 1:
            return False
        if dialed_hosts != [("93.184.216.34", 443), ("93.184.216.35", 443)]:
            return False

        # 若 DNS 返回混合地址，在建立连接前直接拦截，避免发起底层 socket 连接。
        dialed_hosts.clear()
        mixed_resolver = AsyncMock(return_value=["93.184.216.34", "127.0.0.1"])
        with patch.object(http_module, "_resolve_hostname", mixed_resolver):
            try:
                await backend.connect_tcp("mixed.example", 443)
                return False
            except http_module.PrivateIPBlockedError:
                pass
        if dialed_hosts:
            return False

        try:
            await backend.connect_unix_socket("/tmp/akari.sock")
            return False
        except http_module.PrivateIPBlockedError:
            pass
    return True


async def _test_attach_public_ip_guard_direct_vs_proxy():
    import akaribot.core.utils.http as http_module

    with patch.object(
        http_module, "CoreConfig", SimpleNamespace(allow_request_private_ip=False, private_ip_allowlist=[])
    ):
        async with httpx.AsyncClient() as direct_client:
            http_module.attach_public_ip_guard(direct_client)
            # 重复调用保持幂等，仅包裹 1 次后端并保留 1 个请求钩子。
            http_module.attach_public_ip_guard(direct_client)
            direct_ok = (
                isinstance(direct_client._transport._pool._network_backend, http_module._PublicOnlyNetworkBackend)
                and len(direct_client.event_hooks["request"]) == 1
            )

        async with httpx.AsyncClient(proxy="http://127.0.0.1:7890") as proxy_client:
            http_module.attach_public_ip_guard(proxy_client)
            proxy_pools = [mounted._pool for mounted in proxy_client._mounts.values()]
            proxy_ok = (
                bool(proxy_pools)
                and all(
                    not isinstance(pool._network_backend, http_module._PublicOnlyNetworkBackend) for pool in proxy_pools
                )
                and len(proxy_client.event_hooks["request"]) == 1
            )
    return direct_ok and proxy_ok


async def _test_request_url_skips_retry_on_private_ip_and_wraps_gaierror():
    import socket

    import akaribot.core.utils.http as http_module
    from akaribot.core.constants.exceptions import ExternalException

    original_async_client = httpx.AsyncClient
    client_calls = 0

    def counting_client(*args, **kwargs):
        nonlocal client_calls
        client_calls += 1
        kwargs["transport"] = httpx.MockTransport(lambda _req: httpx.Response(200, text="unexpected"))
        return original_async_client(*args, **kwargs)

    with (
        patch.object(
            http_module, "CoreConfig", SimpleNamespace(allow_request_private_ip=False, private_ip_allowlist=[])
        ),
        patch.object(http_module, "Info", SimpleNamespace(http_mock_enabled=False)),
        patch.object(http_module.httpx, "AsyncClient", counting_client),
    ):
        try:
            await http_module.request_url("http://127.0.0.1/secret", "GET", attempt=3)
            return False
        except http_module.PrivateIPBlockedError:
            pass
        if client_calls != 1:
            return False

        failing_dns = AsyncMock(side_effect=socket.gaierror("name not known"))
        with patch.object(http_module, "_resolve_hostname", failing_dns):
            try:
                await http_module.request_url("https://nonexistent.invalid/path", "GET", attempt=1)
                return False
            except ExternalException:
                pass
    return True


def _test_core_api_exports_http_guards():
    from akaribot.core.api import PrivateIPBlockedError, attach_public_ip_guard, private_ip_check
    import akaribot.core.utils.http as http_module

    return (
        PrivateIPBlockedError is http_module.PrivateIPBlockedError
        and private_ip_check is http_module.private_ip_check
        and attach_public_ip_guard is http_module.attach_public_ip_guard
    )


@func_case
async def test_http(tester: Tester):
    """akaribot.core.utils.http 模块的 HTTP 工具纯函数测试"""
    await tester.test(_test_url_pattern_match, "url_pattern 匹配 URL 测试")
    await tester.test(_test_private_ip_check_blocks_non_global, "private_ip_check 拒绝非公网 IP 测试")
    await tester.test(_test_private_ip_check_blocks_mapped_ipv6, "private_ip_check 拒绝 IPv4-mapped IPv6 测试")
    await tester.test(
        _test_private_ip_check_blocks_special_ipv6_and_cgnat,
        "private_ip_check 拒绝 NAT64 内网、废弃 IPv4 兼容、CGNAT 与带作用域 IPv6 测试",
    )
    await tester.test(_test_private_ip_check_blocks_disallowed_schemes, "private_ip_check 拒绝非 HTTP 协议测试")
    await tester.test(_test_private_ip_allowlist_rules, "private_ip_allowlist IP、CIDR 与域名白名单测试")
    await tester.test(_test_private_ip_check_checks_all_dns_results, "private_ip_check 检查全部 DNS 结果测试")
    await tester.test(_test_private_ip_check_allows_global_dns_results, "private_ip_check 放行公网 DNS 结果测试")
    await tester.test(_test_private_ip_check_blocks_empty_dns_results, "private_ip_check 拒绝空 DNS 结果测试")
    await tester.test(
        _test_public_network_backend_pins_resolved_ip_and_blocks_rebinding,
        "建立连接层单次 DNS 解析与目标 IP 绑定防重绑定测试",
    )
    await tester.test(
        _test_attach_public_ip_guard_direct_vs_proxy, "attach_public_ip_guard 区分直接连接与代理连接池测试"
    )
    await tester.test(_test_request_url_checks_redirect_before_sending, "request_url 重定向逐跳检查测试")
    await tester.test(_test_request_url_private_ip_opt_outs, "request_url 私网放行开关测试")
    await tester.test(
        _test_request_url_skips_retry_on_private_ip_and_wraps_gaierror,
        "request_url 私网拦截跳过重试且 DNS 失败转 ExternalException 测试",
    )
    await tester.test(
        _test_request_url_follows_dynamic_config_and_offloads_cookies,
        "request_url 动态读取配置并通过 to_thread 解析 cookies 测试",
    )
    await tester.test(_test_core_api_exports_http_guards, "core.api 公开导出私网检查与客户端保护工具测试")
    return tester
