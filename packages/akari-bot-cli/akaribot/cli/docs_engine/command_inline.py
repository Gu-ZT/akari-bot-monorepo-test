"""构建阶段 ``<CommandInline>`` 行内命令前缀替换。

文档页面中的 ``<CommandInline command="..." />`` 在生成 VitePress 源码时按实例配置的 ``command_prefix`` 首项展开为标准 Markdown 行内代码，使正文中的会话命令随实例前缀配置更新。
"""

from __future__ import annotations

import html
import re

from .chat_i18n import _cli_t, _find_tag_end_from, _non_code_spans, _parse_tag_attrs

# 实例未配置可用命令前缀时使用的默认前缀，与 core 默认配置的首项保持一致。
DEFAULT_COMMAND_PREFIX = "~"

_TAG_NAME = "CommandInline"
_TAG_START_PATTERN = re.compile(rf"<{_TAG_NAME}(?=\s|/?>)")
_SCAN_TAG_PATTERN = re.compile(r"<(CommandInline|ChatExample|CommandUsage|ModuleData|ModuleAlias)(?=\s|/?>)")
_CLOSING_TAG_PATTERN = re.compile(rf"</{_TAG_NAME}\s*>")
_BACKTICK_RUN_PATTERN = re.compile(r"`+")


def _format_inline_code(content: str) -> str:
    runs = [len(match.group(0)) for match in _BACKTICK_RUN_PATTERN.finditer(content)]
    fence = "`" * ((max(runs) if runs else 0) + 1)
    needs_pad = (
        content.startswith("`")
        or content.endswith("`")
        or (content.startswith(" ") and content.endswith(" ") and bool(content.strip()))
    )
    return f"{fence} {content} {fence}" if needs_pad else f"{fence}{content}{fence}"


def _extract_attr_map(body: str) -> dict[str, str | None]:
    result: dict[str, str | None] = {}
    for name, value, _quote in _parse_tag_attrs(body):
        result[name] = value
    return result


def _rewrite_command_inline_chunk(
    chunk: str,
    default_prefix: str,
    warnings: list[str],
    source: str,
) -> str:
    parts: list[str] = []
    cursor = 0
    while True:
        match = _SCAN_TAG_PATTERN.search(chunk, cursor)
        if match is None:
            parts.append(chunk[cursor:])
            break
        parts.append(chunk[cursor : match.start()])
        tag_name = match.group(1)
        found = _find_tag_end_from(chunk, match.end())
        if found is None:
            if tag_name == _TAG_NAME:
                warnings.append(_cli_t("cli.docs.command_inline.unclosed_tag", source=source))
            parts.append(chunk[match.start() :])
            break
        tag_end, self_closing = found
        open_tag = chunk[match.start() : tag_end]
        if tag_name != _TAG_NAME:
            parts.append(open_tag)
            cursor = tag_end
            continue

        body = open_tag[len(f"<{_TAG_NAME}") : -2 if self_closing else -1]
        attrs = _extract_attr_map(body)

        inner_text = ""
        full_end = tag_end
        if not self_closing:
            closing_match = _CLOSING_TAG_PATTERN.search(chunk, tag_end)
            if (
                closing_match is None
                or "\n" in chunk[tag_end : closing_match.start()]
                or _TAG_START_PATTERN.search(chunk, tag_end, closing_match.start()) is not None
            ):
                warnings.append(_cli_t("cli.docs.command_inline.unclosed_tag", source=source))
                parts.append(open_tag)
                cursor = tag_end
                continue
            inner_text = chunk[tag_end : closing_match.start()]
            full_end = closing_match.end()

        raw_tag = chunk[match.start() : full_end]
        raw_command = attrs.get("command")
        command = html.unescape(raw_command).strip() if raw_command is not None else html.unescape(inner_text).strip()
        if not command:
            warnings.append(_cli_t("cli.docs.command_inline.missing_command", source=source))
            parts.append(raw_tag)
            cursor = full_end
            continue

        if "prefix" in attrs and attrs["prefix"] is not None:
            effective_prefix = html.unescape(attrs["prefix"]).strip()
        else:
            effective_prefix = default_prefix

        parts.append(_format_inline_code(f"{effective_prefix}{command}"))
        cursor = full_end
    return "".join(parts)


def compile_command_inlines(
    text: str,
    command_prefix: str = "",
    *,
    source: str = "",
    warnings: list[str] | None = None,
) -> str:
    """将 Markdown 正文中的 ``<CommandInline>`` 标签展开为带命令前缀的行内代码。

    代码块、行内代码、HTML 注释与 YAML front matter 保持原样。实例未配置前缀时使用 :data:`DEFAULT_COMMAND_PREFIX`。标签明确传入 ``prefix`` 属性时优先采用该属性值。

    :param text: Markdown 页面文本。
    :param command_prefix: 实例配置解析出的首个命令前缀，为空时回退至默认前缀。
    :param source: 当前页面路径标识，用于警告定位。
    :param warnings: 警告收集列表，省略时忽略警告输出。
    :return: 处理后的 Markdown 页面文本。
    """
    if f"<{_TAG_NAME}" not in text:
        return text
    sink = warnings if warnings is not None else []
    default_prefix = (command_prefix or "").strip() or DEFAULT_COMMAND_PREFIX
    parts: list[str] = []
    for start, end, is_code in _non_code_spans(text):
        chunk = text[start:end]
        if is_code or f"<{_TAG_NAME}" not in chunk:
            parts.append(chunk)
            continue
        parts.append(_rewrite_command_inline_chunk(chunk, default_prefix, sink, source or "page"))
    return "".join(parts)
