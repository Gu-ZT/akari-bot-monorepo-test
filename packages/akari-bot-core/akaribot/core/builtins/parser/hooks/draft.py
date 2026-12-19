"""SessionInfo 会话草稿，允许入口 Hook 修改有限字段，仅在执行成功后提交。"""

from __future__ import annotations

from copy import deepcopy
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from akaribot.core.builtins.session.info import SessionInfo

WRITABLE_FIELDS = frozenset({"tmp", "prefixes", "messages", "bot_name", "muted", "locale_lang"})
_UNSET = object()


class SessionDraftError(RuntimeError):
    """草稿使用错误，包括重复提交、已撤销或无效字段。"""


def _copy_messages(messages):
    if messages is None:
        return None
    from akaribot.core.builtins.message.chain import MessageChain, MessageNodes

    if isinstance(messages, MessageChain):
        return MessageChain.assign(list(messages.values))
    if isinstance(messages, MessageNodes):
        return MessageNodes.assign(
            [MessageChain.assign(list(node.values)) for node in messages.values], name=messages.name
        )
    raise SessionDraftError(f"messages must be MessageChain | MessageNodes | None, got {type(messages).__name__}")


class SessionDraft:
    """从已提交 SessionInfo 构建的独立草稿。"""

    __slots__ = (
        "_source",
        "_tmp",
        "_prefixes",
        "_messages",
        "_bot_name",
        "_muted",
        "_locale_lang",
        "_dirty",
        "_committed",
        "_revoked",
    )

    def __init__(self, session_info: "SessionInfo"):
        self._source = session_info
        # 字段按写时复制延迟克隆，未访问草稿的 Hook 跳过容器深拷贝与消息链复制。
        self._tmp: Any = _UNSET
        self._prefixes: Any = _UNSET
        self._messages: Any = _UNSET
        self._bot_name: Any = _UNSET
        self._muted: Any = _UNSET
        self._locale_lang: Any = _UNSET
        self._dirty: set[str] = set()
        self._committed = False
        self._revoked = False

    @property
    def session_info(self):
        """只读视图，修改字段必须通过草稿提交。"""
        from .context import SessionInfoView

        return SessionInfoView(self._source)

    @property
    def source(self):
        return self.session_info

    @property
    def committed(self) -> bool:
        return self._committed

    @property
    def revoked(self) -> bool:
        return self._revoked

    def _ensure_open(self):
        if self._committed:
            raise SessionDraftError("Draft already committed.")
        if self._revoked:
            raise SessionDraftError("Draft revoked.")

    def _ensure_tmp(self) -> dict[str, Any]:
        if self._tmp is _UNSET:
            self._tmp = deepcopy(dict(getattr(self._source, "tmp", None) or {}))
        return self._tmp

    def _ensure_prefixes(self) -> list[str]:
        if self._prefixes is _UNSET:
            self._prefixes = list(getattr(self._source, "prefixes", None) or [])
        return self._prefixes

    def _ensure_messages(self):
        if self._messages is _UNSET:
            self._messages = _copy_messages(getattr(self._source, "messages", None))
        return self._messages

    # 可写容器允许就地修改，因此在读取属性时即标记为已修改，并在提交时统一生成快照。

    @property
    def tmp(self) -> dict[str, Any]:
        self._ensure_open()
        self._dirty.add("tmp")
        return self._ensure_tmp()

    @tmp.setter
    def tmp(self, value: dict[str, Any]):
        self._ensure_open()
        self._tmp = deepcopy(dict(value or {}))
        self._dirty.add("tmp")

    @property
    def prefixes(self) -> list[str]:
        self._ensure_open()
        self._dirty.add("prefixes")
        return self._ensure_prefixes()

    @prefixes.setter
    def prefixes(self, value: list[str]):
        self._ensure_open()
        self._prefixes = list(value or [])
        self._dirty.add("prefixes")

    @property
    def messages(self):
        self._ensure_open()
        self._dirty.add("messages")
        return self._ensure_messages()

    @messages.setter
    def messages(self, value):
        self._ensure_open()
        self._messages = _copy_messages(value)
        self._dirty.add("messages")

    @property
    def bot_name(self) -> str | None:
        self._ensure_open()
        if self._bot_name is _UNSET:
            return getattr(self._source, "bot_name", None)
        return self._bot_name

    @bot_name.setter
    def bot_name(self, value: str | None):
        self._ensure_open()
        self._bot_name = value
        self._dirty.add("bot_name")

    @property
    def muted(self) -> bool | None:
        self._ensure_open()
        if self._muted is _UNSET:
            return getattr(self._source, "muted", None)
        return self._muted

    @muted.setter
    def muted(self, value: bool | None):
        self._ensure_open()
        self._muted = value
        self._dirty.add("muted")

    @property
    def locale_lang(self) -> str | None:
        self._ensure_open()
        if self._locale_lang is _UNSET:
            locale = getattr(self._source, "locale", None)
            # Locale 实际字段为 locale（而非 lang）。
            return getattr(locale, "locale", None) or getattr(locale, "lang", None)
        return self._locale_lang

    @locale_lang.setter
    def locale_lang(self, value: str):
        self._ensure_open()
        if not isinstance(value, str) or not value.strip():
            raise SessionDraftError("locale_lang must be a non-empty str")
        self._locale_lang = value
        self._dirty.add("locale_lang")

    def set_tmp(self, key: str, value: str) -> None:
        self._ensure_open()
        if not isinstance(key, str) or not isinstance(value, str):
            raise SessionDraftError("tmp keys/values must be str")
        self._ensure_tmp()[key] = value
        self._dirty.add("tmp")

    def pop_tmp(self, key: str, default: Any = None) -> Any:
        self._ensure_open()
        self._dirty.add("tmp")
        return self._ensure_tmp().pop(key, default)

    def revoke(self) -> None:
        self._revoked = True

    @property
    def dirty_fields(self) -> frozenset[str]:
        return frozenset(self._dirty)

    def _prepare_commit(self) -> dict[str, Any]:
        prepared: dict[str, Any] = {}
        if "tmp" in self._dirty:
            tmp_snapshot: dict[str, str] = {}
            for k, v in self._tmp.items():
                if not isinstance(k, str) or not isinstance(v, str):
                    raise SessionDraftError(f"tmp entries must be str->str, got {type(k).__name__}->{type(v).__name__}")
                tmp_snapshot[k] = v
            prepared["tmp"] = tmp_snapshot
        if "prefixes" in self._dirty:
            prefixes = list(self._prefixes)
            for p in prefixes:
                if not isinstance(p, str):
                    raise SessionDraftError(f"prefixes entries must be str, got {type(p).__name__}")
            prepared["prefixes"] = prefixes
        if "messages" in self._dirty:
            prepared["messages"] = _copy_messages(self._messages)
        if "bot_name" in self._dirty:
            bot_name = self._bot_name
            if bot_name is not None and not isinstance(bot_name, str):
                raise SessionDraftError("bot_name must be str | None")
            prepared["bot_name"] = bot_name
        if "muted" in self._dirty:
            muted = self._muted
            if muted is not None and not isinstance(muted, bool):
                raise SessionDraftError("muted must be bool | None")
            prepared["muted"] = muted
        if "locale_lang" in self._dirty:
            locale_lang = self._locale_lang
            if not isinstance(locale_lang, str) or not locale_lang.strip():
                raise SessionDraftError("locale_lang must be a non-empty str")
            prepared["locale_lang"] = locale_lang
        return prepared

    def commit(self) -> "SessionInfo":
        self._ensure_open()
        if not self._dirty:
            self._committed = True
            return self._source
        prepared = self._prepare_commit()
        target = self._source
        # 预先构造 Locale 对象并归入准备阶段。构造失败时中止整次提交，
        # 避免其余字段已写回而 locale 静默回退导致部分提交。
        new_locale = None
        if "locale_lang" in self._dirty:
            # 通过生成接口以保留术语作用域，新建 Locale 会使当前会话之后的渲染回退至基础术语。
            new_locale = target.locale.with_locale(prepared["locale_lang"])
        if "tmp" in self._dirty:
            if not hasattr(target, "tmp") or target.tmp is None:
                target.tmp = {}
            target.tmp.clear()
            target.tmp.update(prepared["tmp"])
        if "prefixes" in self._dirty:
            target.prefixes = prepared["prefixes"]
        if "messages" in self._dirty:
            target.messages = prepared["messages"]
        if "bot_name" in self._dirty:
            target.bot_name = prepared["bot_name"]
        if "muted" in self._dirty:
            target.muted = prepared["muted"]
        if new_locale is not None:
            target.locale = new_locale
        self._committed = True
        return target


def build_session_draft(session_info: "SessionInfo") -> SessionDraft:
    return SessionDraft(session_info)


__all__ = ["SessionDraft", "SessionDraftError", "WRITABLE_FIELDS", "build_session_draft"]
