"""类型转换模块，提供对象序列化与反序列化的通用机制。"""

from collections.abc import Mapping
from datetime import timedelta
from typing import Any

from cattrs import Converter
from cattrs.gen import make_dict_unstructure_fn

import akaribot.core.builtins.message.elements as elements
from akaribot.core.builtins.message.elements import I18NContextElement, ImageElement
from akaribot.core.builtins.session.event_types import EventName
from akaribot.core.builtins.session.union_snapshot import SenderUnionSnapshot, TargetUnionSnapshot
from akaribot.core.builtins.types import MessageElement
from akaribot.core.i18n import Locale
from akaribot.core.logger import Logger

converter = Converter()

_UNION_INFO_NAMES = frozenset({"TargetUnionInfo", "SenderUnionInfo"})
_UNION_INFO_MODULES = frozenset({"akaribot.core.database.models", "akaribot.core.database.union_models"})


def _is_union_info_type(cls: object) -> bool:
    return isinstance(cls, type) and cls.__name__ in _UNION_INFO_NAMES and cls.__module__ in _UNION_INFO_MODULES


def _unstructure_target_union(obj: Any) -> dict[str, Any]:
    if isinstance(obj, type):
        return {"_type": "TargetUnionInfo", "union_id": ""}
    return {"_type": "TargetUnionInfo", **TargetUnionSnapshot.from_orm(obj).to_dict()}


def _unstructure_sender_union(obj: Any) -> dict[str, Any]:
    if isinstance(obj, type):
        return {"_type": "SenderUnionInfo", "union_id": ""}
    return {"_type": "SenderUnionInfo", **SenderUnionSnapshot.from_orm(obj).to_dict()}


def _unstructure_union_info(obj: Any) -> dict[str, Any]:
    type_name = obj.__name__ if isinstance(obj, type) else type(obj).__name__
    if "Sender" in type_name:
        return _unstructure_sender_union(obj)
    return _unstructure_target_union(obj)


def _structure_target_union(o: Any, _cls: Any) -> TargetUnionSnapshot:
    if isinstance(o, TargetUnionSnapshot):
        return o
    if isinstance(o, Mapping):
        return TargetUnionSnapshot.from_dict(o)
    return TargetUnionSnapshot.from_orm(o) if o is not None and not isinstance(o, type) else TargetUnionSnapshot()


def _structure_sender_union(o: Any, _cls: Any) -> SenderUnionSnapshot:
    if isinstance(o, SenderUnionSnapshot):
        return o
    if isinstance(o, Mapping):
        return SenderUnionSnapshot.from_dict(o)
    return SenderUnionSnapshot.from_orm(o) if o is not None and not isinstance(o, type) else SenderUnionSnapshot()


def _structure_union_info(o: Any, cls: Any) -> Any:
    if isinstance(o, Mapping):
        if cls.__name__ == "SenderUnionInfo" or o.get("_type") == "SenderUnionInfo":
            return SenderUnionSnapshot.from_dict(o)
        return TargetUnionSnapshot.from_dict(o)
    return cls


def _message_chain_cls():
    from akaribot.core.builtins.message.chain import MessageChain

    return MessageChain


def elements_to_kwargs(kwargs):
    message_chain_cls = _message_chain_cls()

    Logger.trace(f"kwargs before unstructured: {kwargs}")
    for k in kwargs:
        if isinstance(kwargs[k], MessageElement):
            kwargs[k] = {"_type": type(kwargs[k]).__name__, "element": converter.unstructure(kwargs[k])}
            continue
        if isinstance(kwargs[k], message_chain_cls):
            kwargs[k] = {"_type": type(kwargs[k]).__name__, "element": converter.unstructure(kwargs[k])}
            continue

    Logger.trace(f"kwargs after unstructured: {kwargs}")
    return kwargs


_base_unstructure_image = make_dict_unstructure_fn(ImageElement, converter)


def _unstructure_image_element(obj: ImageElement) -> dict[str, Any]:
    data = _base_unstructure_image(obj)
    # 存在本地路径或远程地址时跳过 Base64 缓存，避免跨进程消息膨胀超出帧大小上限。
    if (obj.path and obj.path.strip()) or getattr(obj, "url", None):
        data["cached_b64"] = None
    return data


converter.register_unstructure_hook(ImageElement, _unstructure_image_element)


converter.register_unstructure_hook(
    MessageElement,
    lambda obj: {
        "_type": type(obj).__name__,
        **(
            converter.unstructure(obj)
            if not isinstance(obj, I18NContextElement)
            else {"key": obj.key, "disable_joke": obj.disable_joke, "kwargs": elements_to_kwargs(obj.kwargs)}
        ),
    },
)


# 序列化时附带轻量化只读字段快照，使无数据库客户端直接读取场景与用户偏好且不依赖 ORM。
converter.register_unstructure_hook(TargetUnionSnapshot, _unstructure_target_union)
converter.register_unstructure_hook(SenderUnionSnapshot, _unstructure_sender_union)
converter.register_unstructure_hook_func(_is_union_info_type, _unstructure_union_info)

converter.register_unstructure_hook(Locale, lambda obj: {"_type": "Locale", **obj.to_state()})

converter.register_unstructure_hook(timedelta, lambda obj: {"_type": "timedelta", "seconds": obj.total_seconds()})


def kwargs_to_elements(o):
    Logger.trace(f"kwargs before structure: {o}")
    if o["_type"] == "ButtonElement" and "rows" in o:
        rows = [
            elements.ButtonRows.assign([elements.ButtonElement.assign(show, value) for show, value in row.items()])
            for row in o["rows"]
            if isinstance(row, dict)
        ]
        return elements.ButtonFrameElement.assign(rows)
    if o["_type"] == "I18NContextElement":
        for k in o["kwargs"]:
            if (
                isinstance(o["kwargs"][k], dict)
                and hasattr(elements, o["kwargs"][k]["_type"])
                and (g := getattr(elements, o["kwargs"][k]["_type"]))
            ):
                o["kwargs"][k] = converter.structure(o["kwargs"][k]["element"], g)
            if isinstance(o["kwargs"][k], dict) and o["kwargs"][k].get("_type") == "MessageChain":
                o["kwargs"][k] = converter.structure(o["kwargs"][k]["element"], _message_chain_cls())

    s = converter.structure(o, getattr(elements, o["_type"]))
    Logger.trace(f"kwargs after structure: {s}")
    return s


converter.register_structure_hook(MessageElement, lambda o, _: kwargs_to_elements(o))

# 反序列化为轻量只读快照，同时兼容仅包含 union_id 的旧格式数据。
# 服务端在后续处理阶段会按需刷新为完整 ORM 实例。
converter.register_structure_hook(TargetUnionSnapshot, _structure_target_union)
converter.register_structure_hook(SenderUnionSnapshot, _structure_sender_union)
converter.register_structure_hook_func(_is_union_info_type, _structure_union_info)

converter.register_structure_hook(Locale, lambda o, _: Locale.from_state(o))

converter.register_structure_hook(timedelta, lambda o, _: timedelta(seconds=o["seconds"]))

# EventName 的 Literal 分支仅用于类型提示，反序列化时保留任意自定义事件名称。
converter.register_structure_hook(EventName, lambda o, _: o)


__all__ = ["converter"]
