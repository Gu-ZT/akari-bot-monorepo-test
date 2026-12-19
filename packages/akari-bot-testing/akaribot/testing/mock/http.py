"""HTTP 模拟工具，用于拦截并回放网络请求响应。"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any

from akaribot.core.constants.info import Info


def digest_request_body(data: Any) -> str | None:
    """计算请求体的摘要，用于区分同一 URL 上的不同请求。

    :param data: 请求体，可能为 bytes、str 或可转换为字符串的对象。
    :return: 请求体的 SHA256 摘要。请求体为空时返回 None。
    """
    if data is None:
        return None
    if isinstance(data, bytes):
        raw = data
    elif isinstance(data, str):
        raw = data.encode("utf-8")
    else:
        raw = repr(data).encode("utf-8")
    if not raw:
        return None
    return hashlib.sha256(raw).hexdigest()


class MockHTTPResponse:
    """模拟 HTTP 响应。"""

    def __init__(
        self,
        status_code: int = 200,
        json_data: Any = None,
        text: str = "",
        headers: dict[str, str] | None = None,
        content: bytes = b"",
    ):
        self.status_code = status_code
        self._json = json_data
        self.text = text
        self.headers = headers or {}
        self.content = content

    def json(self):
        return self._json

    def read(self) -> bytes:
        """返回响应的二进制内容，与 ``httpx.Response.read`` 行为一致。

        :return: 响应正文的二进制内容，未录制二进制内容时改用 text 的 UTF-8 编码。
        """
        if self.content:
            return self.content
        return self.text.encode("utf-8")

    def raise_for_status(self):
        if 400 <= self.status_code < 600:
            raise Exception(f"HTTP {self.status_code}")

    def __repr__(self):
        return f"MockHTTPResponse(status_code={self.status_code})"


@dataclass
class _Registration:
    pattern: re.Pattern
    response: MockHTTPResponse
    method: str | None = None
    body_digest: str | None = None

    def matches(self, url: str, method: str | None, body_digest: str | None) -> bool:
        if not self.pattern.search(url):
            return False
        if self.method is not None and method is not None and self.method.upper() != method.upper():
            return False
        if self.body_digest is not None and self.body_digest != body_digest:
            return False
        return True

    @property
    def specificity(self) -> int:
        return (2 if self.body_digest is not None else 0) + (1 if self.method is not None else 0)


class HTTPMock:
    """HTTP 请求模拟管理器。"""

    _responses: list[_Registration] = []

    @classmethod
    def register(
        cls,
        url_pattern: str,
        response: MockHTTPResponse,
        method: str | None = None,
        body_digest: str | None = None,
    ):
        """注册 URL 模式的模拟响应。

        :param url_pattern: URL 正则表达式模式。
        :param response: 模拟响应对象。
        :param method: 限定的 HTTP 方法，为 None 时不限制方法。
        :param body_digest: 限定的请求体摘要，为 None 时不限制请求体。
        """
        cls._responses.append(_Registration(re.compile(url_pattern), response, method, body_digest))

    @classmethod
    def register_exact(
        cls,
        url: str,
        response: MockHTTPResponse,
        method: str | None = None,
        body_digest: str | None = None,
    ):
        """注册精确 URL 的模拟响应。

        :param url: 精确的 URL。
        :param response: 模拟响应对象。
        :param method: 限定的 HTTP 方法，为 None 时不限制方法。
        :param body_digest: 限定的请求体摘要，为 None 时不限制请求体。
        """
        cls.register(re.escape(url), response, method, body_digest)

    @classmethod
    def clear(cls):
        """清除全部模拟响应。"""
        cls._responses.clear()

    @classmethod
    def enable(cls, strict: bool | None = None):
        """启用 HTTP 模拟。

        :param strict: 是否禁止未匹配的请求回退至真实网络，为 None 时保持当前设置。
        """
        Info.http_mock_enabled = True
        if strict is not None:
            Info.http_mock_strict = strict

    @classmethod
    def disable(cls):
        """停用 HTTP 模拟。"""
        Info.http_mock_enabled = False
        Info.http_mock_strict = False

    @classmethod
    def is_enabled(cls) -> bool:
        """检查 HTTP 模拟是否启用。"""
        return Info.http_mock_enabled

    @classmethod
    def get_response(cls, url: str, method: str | None = None, data: Any = None) -> MockHTTPResponse | None:
        """获取匹配的模拟响应。

        :param url: 请求的 URL。
        :param method: 请求方法，用于区分同一 URL 上的不同方法。
        :param data: 请求体，用于区分同一 URL 上请求体不同的调用。
        :return: 匹配的模拟响应，无匹配时返回 None。
        """
        body_digest = digest_request_body(data)
        best: _Registration | None = None
        for registration in cls._responses:
            if not registration.matches(url, method, body_digest):
                continue
            if best is None or registration.specificity > best.specificity:
                best = registration
        return best.response if best else None

    @classmethod
    def get_all_responses(cls) -> list[tuple[str, MockHTTPResponse]]:
        """获取全部已注册的模拟响应。

        :return: 由 ``(模式字符串, 响应)`` 组成的列表。
        """
        return [(r.pattern.pattern, r.response) for r in cls._responses]


__all__ = ["HTTPMock", "MockHTTPResponse", "digest_request_body"]
