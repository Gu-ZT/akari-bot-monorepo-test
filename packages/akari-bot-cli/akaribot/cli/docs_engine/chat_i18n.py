"""构建阶段 ``<ChatExample>`` 本地化预处理与 JS 字面量解析。

文档页面中的 ``<ChatExample>`` 支持在机器人回复、按钮与卡片字段中传入本地化键名与参数。

该模块在生成 VitePress 源码时按当前语言视图读取对应包与核心包的 ``locales/``，
完成 ``${var}``、``{TERM:...}`` 与 ``{I18N:...}`` 替换，输出标准组件属性。
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from string import Template
from typing import Any

from akari_bot_i18n.i18n import (
    I18NCODE_PATTERN,
    MAX_I18NCODE_DEPTH,
    TERM_KEY_PREFIX,
    TERM_PARAM_PATTERN,
    TERM_PATTERN,
    TERM_PLACEHOLDER_PREFIX,
    derive_term_candidates,
)
from akari_bot_i18n.utils import flatten_dict

from .model import DocPackage

_DEFAULT_FALLBACKS = ("zh_cn", "en_us")
_SHORT_LOCALE_MAP = {
    "zh": "zh_cn",
    "en": "en_us",
    "ja": "ja_jp",
    "ko": "ko_kr",
}
_STYLE_ALIASES = {
    "t": "title",
    "title": "title",
    "u": "upper",
    "upper": "upper",
    "l": "lower",
    "lower": "lower",
    "c": "capitalize",
    "capitalize": "capitalize",
    "s": "swapcase",
    "swapcase": "swapcase",
}
_UNRESOLVED_VAR_PATTERN = re.compile(r"(?<!\$)\$\{[A-Za-z_][A-Za-z0-9_]*\}")
_FENCE_PATTERN = re.compile(r"^\s*(?:```|~~~)")
_TAG_START_PATTERN = re.compile(r"<ChatExample(?=\s|/?>)")
_ATTR_NAME_PATTERN = re.compile(r"[A-Za-z0-9_:@.-]+")
_IDENT_CHAR_PATTERN = re.compile(r"[A-Za-z0-9_$]")
_USER_PREFIX = re.compile(r"^(?:用户|user)\s*[：:]\s*", re.IGNORECASE)
_BOT_PREFIX = re.compile(r"^(?:机器人|bot)\s*[：:]\s*", re.IGNORECASE)
_CLI_LOCALES_DIR = Path(__file__).resolve().parents[1] / "locales"
_CLI_MSG_CACHE: dict[str, tuple[tuple[tuple[Path, int, int], ...], dict[str, str]]] = {}


def _cli_t(key: str, **params: object) -> str:
    # 直接按文件读取 CLI 语言表，避免在 ChatExample 编译阶段改动全局 i18n 快照状态。
    from akaribot.cli import i18n

    tag = normalize_locale_tag(i18n.current_locale())
    candidates = (
        (_CLI_LOCALES_DIR / "zh_cn.json",)
        if tag == "zh_cn"
        else (_CLI_LOCALES_DIR / "zh_cn.json", _CLI_LOCALES_DIR / f"{tag}.json")
    )
    stamps: list[tuple[Path, int, int]] = []
    for path in candidates:
        try:
            if path.is_file():
                stat = path.stat()
                stamps.append((path.resolve(), stat.st_mtime_ns, stat.st_size))
        except OSError:
            continue
    stamp = tuple(stamps)
    cached = _CLI_MSG_CACHE.get(tag)
    if cached is not None and cached[0] == stamp:
        messages = cached[1]
    else:
        messages = {}
        for path in candidates:
            if not path.is_file():
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                continue
            if isinstance(payload, Mapping):
                for item_key, item_value in payload.items():
                    if isinstance(item_key, str) and isinstance(item_value, str):
                        messages[item_key] = item_value
        _CLI_MSG_CACHE[tag] = (stamp, messages)
    template = messages.get(key)
    if template is None:
        return key
    return Template(template).safe_substitute(**{name: str(val) for name, val in params.items()})


class JsLiteralError(ValueError):
    """JS 字面量语法解析失败。"""


def normalize_locale_tag(tag: str) -> str:
    """将站点语言标签规范化为包内 locale 文件名主干。

    :param tag: 站点语言标签，例如 ``zh-CN`` 或 ``en-US``。
    :return: 小写下划线形式的语言代码，例如 ``zh_cn``。
    """
    cleaned = (tag or "").strip().replace("-", "_").lower()
    if not cleaned:
        return "zh_cn"
    return _SHORT_LOCALE_MAP.get(cleaned, cleaned)


def locale_dirs_for_packages(packages: Sequence[DocPackage]) -> dict[str, Path]:
    """收集目录中各成员包对应的 ``locales/`` 目录。

    :param packages: 文档包序列。
    :return: 包 key 到现存 ``locales/`` 目录路径的映射。
    """
    dirs: dict[str, Path] = {}
    for package in packages:
        candidate = Path(package.doc_path).parent / "locales"
        if candidate.is_dir():
            dirs[package.key] = candidate
    return dirs


def locale_files_for_package(doc_path: Path) -> tuple[Path, ...]:
    """列出与包文档目录同级的全部 locale JSON 文件（包含 ``terms/`` 子目录）。

    :param doc_path: 包文档目录。
    :return: 按路径排序的 JSON 文件元组。
    """
    locales_dir = Path(doc_path).expanduser().resolve().parent / "locales"
    if not locales_dir.is_dir():
        return ()
    found: list[Path] = []
    for path in sorted(locales_dir.glob("*.json")):
        if path.is_file():
            found.append(path)
    terms_dir = locales_dir / "terms"
    if terms_dir.is_dir():
        for path in sorted(terms_dir.glob("*.json")):
            if path.is_file():
                found.append(path)
    return tuple(found)


def _read_locale_json(path: Path) -> dict[str, str]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    if not isinstance(payload, Mapping):
        return {}
    flattened = flatten_dict(dict(payload))
    return {str(key): str(value) for key, value in flattened.items() if isinstance(value, str)}


def _read_terms_json(path: Path) -> dict[str, str]:
    raw = _read_locale_json(path)
    result: dict[str, str] = {}
    for key, value in raw.items():
        full_key = key if key.startswith(TERM_KEY_PREFIX) else f"{TERM_KEY_PREFIX}{key}"
        result[full_key] = value
    return result


def _parse_scope(scope: Any) -> tuple[str, ...]:
    if scope is None:
        return ()
    if isinstance(scope, str):
        tokens = [part.strip() for part in scope.split(".") if part.strip()]
    elif isinstance(scope, Sequence) and not isinstance(scope, (bytes, bytearray)):
        tokens = [str(part).strip() for part in scope if str(part).strip()]
    else:
        return ()
    if not tokens:
        return ()
    try:
        return derive_term_candidates(tokens)
    except ValueError:
        return ()


class LocaleBundle:
    """与全局 i18n 单例隔离的只读构建阶段翻译解析器。

    按“当前包 > 内置模块 > 核心包 > 其余包”的优先级叠加词条，
    按与 ``akari-bot-i18n`` 一致的顺序执行 ``${var}``、``{TERM:...}`` 与 ``{I18N:...}`` 替换。
    """

    def __init__(
        self,
        locale: str,
        translations: Mapping[str, Mapping[str, str]],
        terms: Mapping[str, Mapping[str, str]],
        *,
        fallback_locales: Sequence[str] = _DEFAULT_FALLBACKS,
    ) -> None:
        self.locale = normalize_locale_tag(locale)
        chain: list[str] = [self.locale]
        for item in fallback_locales:
            normalized = normalize_locale_tag(item)
            if normalized not in chain:
                chain.append(normalized)
        self.chain = tuple(chain)
        self._translations = {lang: dict(entries) for lang, entries in translations.items()}
        self._terms = {lang: dict(entries) for lang, entries in terms.items()}

    @classmethod
    def from_packages(
        cls,
        locale: str,
        current_key: str,
        locale_dirs: Mapping[str, Path],
        *,
        fallback_locales: Sequence[str] = _DEFAULT_FALLBACKS,
    ) -> LocaleBundle:
        """从多个包的 ``locales/`` 目录按覆盖优先级构造解析器。

        :param locale: 目标站点语言标签。
        :param current_key: 当前页面所属包的 key。
        :param locale_dirs: 各成员包的 key 到 ``locales/`` 目录的映射。
        :param fallback_locales: 语言回退顺序。
        :return: 构造完成的只读翻译解析器。
        """
        target = normalize_locale_tag(locale)
        languages: list[str] = [target]
        for item in fallback_locales:
            normalized = normalize_locale_tag(item)
            if normalized not in languages:
                languages.append(normalized)

        # 低优先级在前、高优先级在后，后写入的词条覆盖先写入的词条。
        ordered_keys = [key for key in sorted(locale_dirs) if key not in {current_key, "builtin", "core"}]
        for priority_key in ("core", "builtin", current_key):
            if priority_key in locale_dirs and priority_key not in ordered_keys:
                ordered_keys.append(priority_key)

        translations: dict[str, dict[str, str]] = {lang: {} for lang in languages}
        terms: dict[str, dict[str, str]] = {lang: {} for lang in languages}
        for key in ordered_keys:
            directory = locale_dirs[key]
            for lang in languages:
                locale_file = directory / f"{lang}.json"
                if locale_file.is_file():
                    translations[lang].update(_read_locale_json(locale_file))
                terms_file = directory / "terms" / f"{lang}.json"
                if terms_file.is_file():
                    terms[lang].update(_read_terms_json(terms_file))
        return cls(target, translations, terms, fallback_locales=fallback_locales)

    def _lookup_key(self, key: str) -> str | None:
        for lang in self.chain:
            value = self._translations.get(lang, {}).get(key)
            if value is not None:
                return value
        return None

    def _lookup_term(self, name: str, candidates: Sequence[str]) -> str | None:
        base_key = f"{TERM_KEY_PREFIX}{name}"
        for lang in self.chain:
            lang_terms = self._terms.get(lang, {})
            if not lang_terms:
                continue
            for candidate in candidates:
                value = lang_terms.get(f"{TERM_KEY_PREFIX}{name}.{candidate}")
                if value is not None:
                    return value
            value = lang_terms.get(base_key)
            if value is not None:
                return value
        return None

    def _resolve_terms(self, text: str, candidates: Sequence[str], warnings: list[str], source: str) -> str:
        if TERM_PLACEHOLDER_PREFIX not in text:
            return text

        def replace_term(match: re.Match[str]) -> str:
            name = match.group(1)
            found = self._lookup_term(name, candidates)
            if found is None:
                warnings.append(_cli_t("cli.docs.chat_i18n.missing_term", source=source, name=name))
                return match.group(0)
            params_str = match.group(2)
            params = dict(TERM_PARAM_PATTERN.findall(params_str)) if params_str else {}
            style_raw = params.pop("style", "").strip().lower()
            rendered = Template(found).safe_substitute(**params) if params else found
            style = _STYLE_ALIASES.get(style_raw)
            if style == "title":
                rendered = rendered.title()
            elif style == "upper":
                rendered = rendered.upper()
            elif style == "lower":
                rendered = rendered.lower()
            elif style == "capitalize":
                rendered = rendered.capitalize()
            elif style == "swapcase":
                rendered = rendered.swapcase()
            return rendered

        return TERM_PATTERN.sub(replace_term, text)

    def _resolve_i18n_codes(
        self,
        text: str,
        candidates: Sequence[str],
        kwargs: Mapping[str, str],
        warnings: list[str],
        source: str,
    ) -> str:
        if "{I18N:" not in text:
            return text

        def replace_code(match: re.Match[str]) -> str:
            key = html.unescape(match.group(1))
            params_str = match.group(2)
            local_kwargs: dict[str, Any] = dict(kwargs)
            if params_str:
                expanded = self._resolve_i18n_codes(params_str, candidates, kwargs, warnings, source)
                for local_key, value in re.findall(r"(\w+)=([^,]+)", expanded):
                    local_kwargs[html.unescape(local_key)] = html.unescape(value)
            return self.render_key(key, local_kwargs, candidates, warnings, source)

        current = text
        for _ in range(MAX_I18NCODE_DEPTH):
            updated = I18NCODE_PATTERN.sub(replace_code, current)
            if updated == current:
                break
            current = updated
        return current

    def render_key(
        self,
        key: str,
        params: Mapping[str, Any] | None,
        candidates: Sequence[str],
        warnings: list[str],
        source: str,
    ) -> str:
        """按指定键名、参数与术语范围渲染本地化文本。

        :param key: 本地化键名。
        :param params: 插值参数，值支持标量或嵌套的本地化描述对象。
        :param candidates: 术语候选列表。
        :param warnings: 收集缺失键、缺失参数与未解析占位符的列表。
        :param source: 当前文档位置标识，用于构造警告前缀。
        :return: 渲染后的文本。
        """
        template_text = self._lookup_key(key)
        if template_text is None:
            warnings.append(_cli_t("cli.docs.chat_i18n.missing_key", source=source, locale_key=key))
            return f"{{I18N:{key}}}"

        resolved_params: dict[str, str] = {}
        for name, value in (params or {}).items():
            resolved_params[str(name)] = _resolve_param_value(self, value, candidates, warnings, source)

        template = Template(template_text)
        missing = [name for name in template.get_identifiers() if name not in resolved_params]
        if missing:
            joined = ", ".join(missing)
            warnings.append(_cli_t("cli.docs.chat_i18n.missing_params", source=source, locale_key=key, params=joined))

        substituted = template.safe_substitute(**resolved_params)
        with_terms = self._resolve_terms(substituted, candidates, warnings, source)
        rendered = self._resolve_i18n_codes(with_terms, candidates, resolved_params, warnings, source)
        if _UNRESOLVED_VAR_PATTERN.search(rendered) and not missing:
            warnings.append(_cli_t("cli.docs.chat_i18n.unresolved_placeholder", source=source, locale_key=key))
        return rendered


def _resolve_param_value(
    bundle: LocaleBundle,
    value: Any,
    default_candidates: Sequence[str],
    warnings: list[str],
    source: str,
) -> str:
    if isinstance(value, Mapping) and ("key" in value or "parts" in value or "lines" in value or "text" in value):
        return _resolve_text_spec(bundle, value, default_candidates, warnings, source)
    if value is None:
        return ""
    return str(value)


def _resolve_text_spec(
    bundle: LocaleBundle,
    spec: Any,
    default_candidates: Sequence[str],
    warnings: list[str],
    source: str,
) -> str:
    if isinstance(spec, str):
        return spec
    if not isinstance(spec, Mapping):
        return str(spec)
    candidates = _parse_scope(spec["scope"]) if "scope" in spec else tuple(default_candidates)
    if "key" in spec:
        raw_params = spec.get("params")
        params = raw_params if isinstance(raw_params, Mapping) else {}
        return bundle.render_key(str(spec["key"]), params, candidates, warnings, source)
    if "parts" in spec:
        items = spec.get("parts")
        if not isinstance(items, list):
            warnings.append(_cli_t("cli.docs.chat_i18n.parts_not_array", source=source))
            return ""
        return "".join(_resolve_text_spec(bundle, item, candidates, warnings, source) for item in items)
    if "lines" in spec:
        items = spec.get("lines")
        if not isinstance(items, list):
            warnings.append(_cli_t("cli.docs.chat_i18n.lines_not_array", source=source))
            return ""
        return "\n".join(_resolve_text_spec(bundle, item, candidates, warnings, source) for item in items)
    if "text" in spec:
        return str(spec["text"])
    return ""


def _has_i18n_spec(value: Any) -> bool:
    if isinstance(value, Mapping):
        if any(field in value for field in ("key", "parts", "lines", "scope")):
            return True
        return any(_has_i18n_spec(item) for item in value.values())
    if isinstance(value, list):
        return any(_has_i18n_spec(item) for item in value)
    return False


class _JsParser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.length = len(text)
        self.pos = 0

    def parse(self) -> Any:
        self._skip_ws()
        value = self._parse_value()
        self._skip_ws()
        if self.pos != self.length:
            raise JsLiteralError(_cli_t("cli.docs.chat_i18n.js_trailing", offset=self.pos))
        return value

    def _skip_ws(self) -> None:
        while self.pos < self.length:
            char = self.text[self.pos]
            if char.isspace():
                self.pos += 1
                continue
            if char == "/" and self.pos + 1 < self.length:
                nxt = self.text[self.pos + 1]
                if nxt == "/":
                    self.pos += 2
                    while self.pos < self.length and self.text[self.pos] != "\n":
                        self.pos += 1
                    continue
                if nxt == "*":
                    end = self.text.find("*/", self.pos + 2)
                    if end < 0:
                        raise JsLiteralError(_cli_t("cli.docs.chat_i18n.js_unterminated_comment", offset=self.pos))
                    self.pos = end + 2
                    continue
            break

    def _parse_value(self) -> Any:
        self._skip_ws()
        if self.pos >= self.length:
            raise JsLiteralError(_cli_t("cli.docs.chat_i18n.js_unexpected_end"))
        char = self.text[self.pos]
        if char == "{":
            return self._parse_object()
        if char == "[":
            return self._parse_array()
        if char in {"'", '"', "`"}:
            return self._parse_string(char)
        if char == "-" or char.isdigit():
            return self._parse_number()
        for keyword, value in (("true", True), ("false", False), ("null", None), ("undefined", None)):
            if self.text.startswith(keyword, self.pos):
                end = self.pos + len(keyword)
                if end == self.length or not _IDENT_CHAR_PATTERN.match(self.text[end]):
                    self.pos = end
                    return value
        raise JsLiteralError(_cli_t("cli.docs.chat_i18n.js_unexpected_token", token=repr(char), offset=self.pos))

    def _parse_array(self) -> list[Any]:
        self.pos += 1
        items: list[Any] = []
        while True:
            self._skip_ws()
            if self.pos >= self.length:
                raise JsLiteralError(_cli_t("cli.docs.chat_i18n.js_unterminated_array"))
            if self.text[self.pos] == "]":
                self.pos += 1
                return items
            items.append(self._parse_value())
            self._skip_ws()
            if self.pos < self.length and self.text[self.pos] == ",":
                self.pos += 1
                continue
            if self.pos < self.length and self.text[self.pos] == "]":
                self.pos += 1
                return items
            raise JsLiteralError(_cli_t("cli.docs.chat_i18n.js_expected_array_sep", offset=self.pos))

    def _parse_object(self) -> dict[str, Any]:
        self.pos += 1
        result: dict[str, Any] = {}
        while True:
            self._skip_ws()
            if self.pos >= self.length:
                raise JsLiteralError(_cli_t("cli.docs.chat_i18n.js_unterminated_object"))
            if self.text[self.pos] == "}":
                self.pos += 1
                return result
            key = self._parse_key()
            self._skip_ws()
            if self.pos >= self.length or self.text[self.pos] != ":":
                raise JsLiteralError(_cli_t("cli.docs.chat_i18n.js_expected_colon", name=repr(key), offset=self.pos))
            self.pos += 1
            result[key] = self._parse_value()
            self._skip_ws()
            if self.pos < self.length and self.text[self.pos] == ",":
                self.pos += 1
                continue
            if self.pos < self.length and self.text[self.pos] == "}":
                self.pos += 1
                return result
            raise JsLiteralError(_cli_t("cli.docs.chat_i18n.js_expected_object_sep", offset=self.pos))

    def _parse_key(self) -> str:
        char = self.text[self.pos]
        if char in {"'", '"'}:
            return self._parse_string(char)
        start = self.pos
        while self.pos < self.length and _IDENT_CHAR_PATTERN.match(self.text[self.pos]):
            self.pos += 1
        if self.pos == start:
            raise JsLiteralError(_cli_t("cli.docs.chat_i18n.js_expected_key", offset=self.pos))
        return self.text[start : self.pos]

    def _parse_string(self, quote: str) -> str:
        self.pos += 1
        chars: list[str] = []
        while self.pos < self.length:
            char = self.text[self.pos]
            if char == quote:
                self.pos += 1
                return "".join(chars)
            if char == "\\":
                self.pos += 1
                if self.pos >= self.length:
                    raise JsLiteralError(_cli_t("cli.docs.chat_i18n.js_unterminated_escape"))
                esc = self.text[self.pos]
                self.pos += 1
                if esc == "\n":
                    continue
                if esc == "\r":
                    if self.pos < self.length and self.text[self.pos] == "\n":
                        self.pos += 1
                    continue
                simple = {
                    "n": "\n",
                    "r": "\r",
                    "t": "\t",
                    "b": "\b",
                    "f": "\f",
                    "\\": "\\",
                    "'": "'",
                    '"': '"',
                    "/": "/",
                }
                if esc in simple:
                    chars.append(simple[esc])
                elif esc == "u" and self.pos + 4 <= self.length:
                    hex_digits = self.text[self.pos : self.pos + 4]
                    try:
                        chars.append(chr(int(hex_digits, 16)))
                    except ValueError as exc:
                        raise JsLiteralError(
                            _cli_t("cli.docs.chat_i18n.js_invalid_unicode", digits=hex_digits)
                        ) from exc
                    self.pos += 4
                elif esc == "x" and self.pos + 2 <= self.length:
                    hex_digits = self.text[self.pos : self.pos + 2]
                    try:
                        chars.append(chr(int(hex_digits, 16)))
                    except ValueError as exc:
                        raise JsLiteralError(_cli_t("cli.docs.chat_i18n.js_invalid_hex", digits=hex_digits)) from exc
                    self.pos += 2
                else:
                    chars.append(esc)
                continue
            chars.append(char)
            self.pos += 1
        raise JsLiteralError(_cli_t("cli.docs.chat_i18n.js_unterminated_string"))

    def _parse_number(self) -> int | float:
        match = re.match(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?", self.text[self.pos :])
        if not match:
            raise JsLiteralError(_cli_t("cli.docs.chat_i18n.js_invalid_number", offset=self.pos))
        token = match.group(0)
        self.pos += len(token)
        if "." in token or "e" in token or "E" in token:
            return float(token)
        return int(token)


def parse_js_literal(text: str) -> Any:
    """解析 Vue 模板属性中的 JS 对象或数组字面量。

    :param text: JS 字面量源码文本。
    :return: 对应的 Python 值。
    :raises JsLiteralError: 语法无效或包含未支持的表达式。
    """
    return _JsParser(text).parse()


def _parse_tag_attrs(body: str) -> list[tuple[str, str | None, str]]:
    attrs: list[tuple[str, str | None, str]] = []
    pos = 0
    length = len(body)
    while pos < length:
        while pos < length and body[pos].isspace():
            pos += 1
        if pos >= length:
            break
        match = _ATTR_NAME_PATTERN.match(body, pos)
        if not match:
            pos += 1
            continue
        name = match.group(0)
        pos = match.end()
        while pos < length and body[pos].isspace():
            pos += 1
        if pos >= length or body[pos] != "=":
            attrs.append((name, None, ""))
            continue
        pos += 1
        while pos < length and body[pos].isspace():
            pos += 1
        if pos >= length:
            attrs.append((name, "", '"'))
            break
        quote = body[pos]
        if quote in {'"', "'"}:
            pos += 1
            start = pos
            while pos < length and body[pos] != quote:
                pos += 1
            value = body[start:pos]
            if pos < length:
                pos += 1
            attrs.append((name, value, quote))
        else:
            start = pos
            while pos < length and not body[pos].isspace():
                pos += 1
            attrs.append((name, body[start:pos], ""))
    return attrs


def _find_tag_end_from(text: str, pos: int) -> tuple[int, bool] | None:
    length = len(text)
    quote: str | None = None
    while pos < length:
        char = text[pos]
        if quote is not None:
            if char == quote:
                quote = None
            pos += 1
            continue
        if char in {'"', "'"}:
            quote = char
            pos += 1
            continue
        if char == "/" and pos + 1 < length and text[pos + 1] == ">":
            return pos + 2, True
        if char == ">":
            return pos + 1, False
        pos += 1
    return None


def _find_tag_end(text: str, start: int) -> tuple[int, bool] | None:
    return _find_tag_end_from(text, start + len("<ChatExample"))


def _encode_json_attr(name: str, value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return f'{name}="{html.escape(raw, quote=True)}"'


def _encode_text_attr(name: str, value: str) -> str:
    return f'{name}="{html.escape(value, quote=True)}"'


def _resolve_message(
    bundle: LocaleBundle,
    item: Any,
    default_candidates: Sequence[str],
    warnings: list[str],
    source: str,
) -> dict[str, Any]:
    if not isinstance(item, Mapping):
        return {"role": "bot", "text": str(item)}
    role = str(item.get("role") or "bot")
    resolved_text = _resolve_text_spec(bundle, item, default_candidates, warnings, source)
    output: dict[str, Any] = {"role": role, "text": resolved_text}
    if item.get("markdown") is True:
        output["markdown"] = True
    return output


def _coerce_reply_entry(
    bundle: LocaleBundle,
    entry: Any,
    default_candidates: Sequence[str],
    warnings: list[str],
    source: str,
) -> dict[str, Any]:
    if isinstance(entry, Mapping):
        return _resolve_message(bundle, entry, default_candidates, warnings, source)
    text = str(entry)
    user = _USER_PREFIX.match(text)
    if user:
        return {"role": "user", "text": text[user.end() :]}
    bot = _BOT_PREFIX.match(text)
    if bot:
        return {"role": "bot", "text": text[bot.end() :]}
    return {"role": "bot", "text": text}


def _resolve_button(
    bundle: LocaleBundle,
    button: Any,
    default_candidates: Sequence[str],
    warnings: list[str],
    source: str,
) -> Any:
    if not isinstance(button, Mapping):
        return button
    candidates = _parse_scope(button["scope"]) if "scope" in button else tuple(default_candidates)
    output: dict[str, Any] = {}
    for field, value in button.items():
        if field == "scope":
            continue
        if field in {"label", "loading"}:
            output[field] = _resolve_text_spec(bundle, value, candidates, warnings, source)
        elif field == "messages" and isinstance(value, list):
            output["messages"] = [_resolve_message(bundle, item, candidates, warnings, source) for item in value]
        elif field == "reply":
            if isinstance(value, Mapping):
                resolved_msg = _resolve_message(bundle, value, candidates, warnings, source)
                if resolved_msg.get("markdown") is True or resolved_msg.get("role") != "bot":
                    output.setdefault("messages", []).append(resolved_msg)
                else:
                    output["reply"] = resolved_msg["text"]
            elif isinstance(value, list) and any(isinstance(entry, Mapping) for entry in value):
                output["messages"] = [
                    _coerce_reply_entry(bundle, entry, candidates, warnings, source) for entry in value
                ]
            else:
                output["reply"] = value
        elif field == "buttons" and isinstance(value, list):
            output["buttons"] = [_resolve_button(bundle, child, candidates, warnings, source) for child in value]
        else:
            output[field] = value
    return output


def _resolve_card(
    bundle: LocaleBundle,
    card: Any,
    default_candidates: Sequence[str],
    warnings: list[str],
    source: str,
) -> Any:
    if not isinstance(card, Mapping):
        return card
    candidates = _parse_scope(card["scope"]) if "scope" in card else tuple(default_candidates)
    output: dict[str, Any] = {}
    for field, value in card.items():
        if field == "scope":
            continue
        if isinstance(value, Mapping) and _has_i18n_spec(value):
            output[field] = _resolve_text_spec(bundle, value, candidates, warnings, source)
        else:
            output[field] = value
    return output


def _rewrite_chat_tag(
    tag_text: str,
    self_closing: bool,
    bundle: LocaleBundle,
    warnings: list[str],
    source: str,
) -> str:
    body = tag_text[len("<ChatExample") : -2 if self_closing else -1]
    attrs = _parse_tag_attrs(body)

    default_scope: Any = None
    parsed_bindings: dict[str, Any] = {}
    needs_rewrite = False

    for name, value, _quote in attrs:
        if name == "scope" and value is not None:
            default_scope = html.unescape(value)
            needs_rewrite = True
        elif name in {":scope", "v-bind:scope"} and value is not None:
            try:
                default_scope = parse_js_literal(html.unescape(value))
            except JsLiteralError as exc:
                warnings.append(_cli_t("cli.docs.chat_i18n.attr_parse_failed", source=source, name=name, error=exc))
                return tag_text
            needs_rewrite = True
        elif (
            name
            in {
                ":messages",
                "v-bind:messages",
                ":buttons",
                "v-bind:buttons",
                ":caption",
                "v-bind:caption",
                ":card",
                "v-bind:card",
            }
            and value is not None
        ):
            try:
                parsed = parse_js_literal(html.unescape(value))
            except JsLiteralError as exc:
                warnings.append(_cli_t("cli.docs.chat_i18n.attr_parse_failed", source=source, name=name, error=exc))
                return tag_text
            canonical = ":" + name.removeprefix("v-bind:") if name.startswith("v-bind:") else name
            parsed_bindings[canonical] = parsed
            if _has_i18n_spec(parsed):
                needs_rewrite = True

    if not needs_rewrite:
        return tag_text

    candidates = _parse_scope(default_scope)
    rendered_attrs: list[str] = []
    for name, value, quote in attrs:
        if name in {"scope", ":scope", "v-bind:scope"}:
            continue
        canonical = ":" + name.removeprefix("v-bind:") if name.startswith("v-bind:") else name
        if canonical == ":messages" and canonical in parsed_bindings:
            raw_messages = parsed_bindings[canonical]
            if not isinstance(raw_messages, list):
                warnings.append(_cli_t("cli.docs.chat_i18n.messages_not_array", source=source))
                return tag_text
            resolved_messages = [_resolve_message(bundle, item, candidates, warnings, source) for item in raw_messages]
            rendered_attrs.append(_encode_json_attr(":messages", resolved_messages))
        elif canonical == ":buttons" and canonical in parsed_bindings:
            raw_buttons = parsed_bindings[canonical]
            if not isinstance(raw_buttons, list):
                warnings.append(_cli_t("cli.docs.chat_i18n.buttons_not_array", source=source))
                return tag_text
            resolved_buttons = [_resolve_button(bundle, item, candidates, warnings, source) for item in raw_buttons]
            rendered_attrs.append(_encode_json_attr(":buttons", resolved_buttons))
        elif canonical == ":caption" and canonical in parsed_bindings:
            caption_spec = parsed_bindings[canonical]
            if isinstance(caption_spec, Mapping) and _has_i18n_spec(caption_spec):
                resolved_caption = _resolve_text_spec(bundle, caption_spec, candidates, warnings, source)
                rendered_attrs.append(_encode_text_attr("caption", resolved_caption))
            else:
                rendered_attrs.append(_encode_json_attr(":caption", caption_spec))
        elif canonical == ":card" and canonical in parsed_bindings:
            resolved_card = _resolve_card(bundle, parsed_bindings[canonical], candidates, warnings, source)
            rendered_attrs.append(_encode_json_attr(":card", resolved_card))
        elif value is None:
            rendered_attrs.append(name)
        elif quote:
            rendered_attrs.append(f"{name}={quote}{value}{quote}")
        else:
            rendered_attrs.append(f"{name}={value}")

    closing = " />" if self_closing else ">"
    joined = " ".join(rendered_attrs)
    return f"<ChatExample {joined}{closing}" if joined else f"<ChatExample{closing}"


_VUE_TAG_START_PATTERN = re.compile(r"<(?:ChatExample|ModuleData|ModuleAlias|CommandInline)(?=\s|/?>)")


def _find_inline_code_end(chunk: str, start: int, tick_count: int) -> int:
    pos = start
    length = len(chunk)
    while pos < length:
        if chunk[pos] == "`":
            run_end = pos
            while run_end < length and chunk[run_end] == "`":
                run_end += 1
            if run_end - pos == tick_count:
                return run_end
            pos = run_end
            continue
        pos += 1
    return -1


def _non_code_spans(text: str) -> Iterable[tuple[int, int, bool]]:
    lines = text.splitlines(keepends=True)
    segments: list[tuple[str, bool]] = []
    fenced = False
    buffer: list[str] = []

    def flush(is_code: bool) -> None:
        if buffer:
            segments.append(("".join(buffer), is_code))
            buffer.clear()

    start_index = 0
    if lines and lines[0].strip() == "---":
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                segments.append(("".join(lines[: index + 1]), True))
                start_index = index + 1
                break

    for line in lines[start_index:]:
        if _FENCE_PATTERN.match(line):
            if not fenced:
                flush(False)
                fenced = True
                buffer.append(line)
            else:
                buffer.append(line)
                flush(True)
                fenced = False
            continue
        buffer.append(line)
    flush(fenced)

    offset = 0
    for chunk, is_code in segments:
        if is_code:
            yield offset, offset + len(chunk), True
            offset += len(chunk)
            continue
        pos = 0
        length = len(chunk)
        plain_start = 0
        while pos < length:
            if chunk.startswith("<!--", pos):
                end = chunk.find("-->", pos + 4)
                end = length if end < 0 else end + 3
                if pos > plain_start:
                    yield offset + plain_start, offset + pos, False
                yield offset + pos, offset + end, True
                pos = end
                plain_start = pos
                continue
            tag_match = _VUE_TAG_START_PATTERN.match(chunk, pos)
            if tag_match is not None:
                found = _find_tag_end_from(chunk, tag_match.end())
                if found is not None:
                    pos = found[0]
                    continue
            if chunk[pos] == "`":
                tick_end = pos
                while tick_end < length and chunk[tick_end] == "`":
                    tick_end += 1
                end = _find_inline_code_end(chunk, tick_end, tick_end - pos)
                if end >= 0:
                    if pos > plain_start:
                        yield offset + plain_start, offset + pos, False
                    yield offset + pos, offset + end, True
                    pos = end
                    plain_start = pos
                    continue
                pos = tick_end
                continue
            pos += 1
        if plain_start < length:
            yield offset + plain_start, offset + length, False
        offset += length


def compile_chat_examples(
    text: str,
    bundle: LocaleBundle,
    *,
    source: str = "",
    warnings: list[str] | None = None,
) -> str:
    """将 Markdown 正文中的构建阶段 ``<ChatExample>`` 本地化键展开为标准属性。

    仅处理包含 ``scope``、``key``、``parts`` 或 ``lines`` 的标签。纯文本与 ``:log`` 标签保持原样。

    :param text: Markdown 页面文本。
    :param bundle: 当前包与语言视图对应的翻译解析器。
    :param source: 当前页面路径标识，用于警告定位。
    :param warnings: 警告收集列表，省略时忽略警告输出。
    :return: 处理后的 Markdown 页面文本。
    """
    if "<ChatExample" not in text:
        return text
    sink = warnings if warnings is not None else []
    parts: list[str] = []
    for start, end, is_code in _non_code_spans(text):
        chunk = text[start:end]
        if is_code or "<ChatExample" not in chunk:
            parts.append(chunk)
            continue
        cursor = 0
        while True:
            match = _TAG_START_PATTERN.search(chunk, cursor)
            if match is None:
                parts.append(chunk[cursor:])
                break
            parts.append(chunk[cursor : match.start()])
            found = _find_tag_end(chunk, match.start())
            if found is None:
                parts.append(chunk[match.start() :])
                break
            tag_end, self_closing = found
            raw_tag = chunk[match.start() : tag_end]
            parts.append(_rewrite_chat_tag(raw_tag, self_closing, bundle, sink, source or "page"))
            cursor = tag_end
    return "".join(parts)


_MODULE_DATA_PATTERN = re.compile(r"<ModuleData(?=\s|/?>)")
_MODULE_ALIAS_PATTERN = re.compile(r"<ModuleAlias(?=\s|/?>)")


def inject_module_fact_props(text: str, facts: Mapping[str, Any]) -> str:
    """为省略参数的 ``<ModuleData />`` 与 ``<ModuleAlias />`` 自动补齐包级静态属性。

    :param text: Markdown 页面文本。
    :param facts: 当前包的静态采集结构化数据映射。
    :return: 处理后的 Markdown 页面文本。
    """
    if "<ModuleData" not in text and "<ModuleAlias" not in text:
        return text
    manifest = facts.get("manifest") if isinstance(facts.get("manifest"), Mapping) else {}
    owned_tables = [str(item).strip() for item in manifest.get("owned_tables", ()) if str(item).strip()]
    aliases = [str(item).strip() for item in facts.get("aliases", ()) if str(item).strip()]
    if not owned_tables and not aliases:
        return text

    parts: list[str] = []
    for start, end, is_code in _non_code_spans(text):
        chunk = text[start:end]
        if is_code or ("<ModuleData" not in chunk and "<ModuleAlias" not in chunk):
            parts.append(chunk)
            continue
        if owned_tables and "<ModuleData" in chunk:
            chunk = _inject_missing_attr(chunk, _MODULE_DATA_PATTERN, "ModuleData", "tables", ",".join(owned_tables))
        if aliases and "<ModuleAlias" in chunk:
            chunk = _inject_missing_attr(chunk, _MODULE_ALIAS_PATTERN, "ModuleAlias", "names", ",".join(aliases))
        parts.append(chunk)
    return "".join(parts)


def _inject_missing_attr(
    chunk: str,
    pattern: re.Pattern[str],
    tag_name: str,
    attr_name: str,
    attr_value: str,
) -> str:
    parts: list[str] = []
    cursor = 0
    prefix_len = len(f"<{tag_name}")
    while True:
        match = pattern.search(chunk, cursor)
        if match is None:
            parts.append(chunk[cursor:])
            break
        parts.append(chunk[cursor : match.start()])
        pos = match.start() + prefix_len
        quote: str | None = None
        tag_end = -1
        self_closing = False
        while pos < len(chunk):
            char = chunk[pos]
            if quote is not None:
                if char == quote:
                    quote = None
                pos += 1
                continue
            if char in {'"', "'"}:
                quote = char
                pos += 1
                continue
            if char == "/" and pos + 1 < len(chunk) and chunk[pos + 1] == ">":
                tag_end = pos + 2
                self_closing = True
                break
            if char == ">":
                tag_end = pos + 1
                break
            pos += 1
        if tag_end < 0:
            parts.append(chunk[match.start() :])
            break
        raw_tag = chunk[match.start() : tag_end]
        body = raw_tag[prefix_len : -2 if self_closing else -1]
        attrs = _parse_tag_attrs(body)
        existing = {name.removeprefix("v-bind:").lstrip(":") for name, _val, _q in attrs}
        if attr_name in existing:
            parts.append(raw_tag)
        else:
            injected = _encode_text_attr(attr_name, attr_value)
            closing = " />" if self_closing else ">"
            trimmed = body.strip()
            updated = f"<{tag_name} {injected} {trimmed}{closing}" if trimmed else f"<{tag_name} {injected}{closing}"
            parts.append(updated)
        cursor = tag_end
    return "".join(parts)
