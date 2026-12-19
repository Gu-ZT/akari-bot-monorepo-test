"""TUI 插槽协议与入口发现。

通过 ``importlib.metadata`` 发现外部包声明的 ``akaribot.tui.slots`` 入口，无需直接依赖具体品牌资源包。
"""

from __future__ import annotations

import importlib.metadata
import inspect
import logging
import secrets
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from akaribot.cli import i18n

_logger = logging.getLogger(__name__)

TUI_SLOT_GROUP = "akaribot.tui.slots"
MASCOT_SLOT = "mascot"

__all__ = [
    "MASCOT_SLOT",
    "TUI_SLOT_GROUP",
    "MascotSlotProvider",
    "PixelFrameProtocol",
    "SlotDescriptorProtocol",
    "SlotLoadReport",
    "discover_slot_entry_points",
    "load_mascot_slot",
    "probe_mascot_slot",
]


@runtime_checkable
class SlotDescriptorProtocol(Protocol):
    """插槽提供方声明的静态元数据协议。"""

    @property
    def slot(self) -> str: ...

    @property
    def provider_id(self) -> str: ...

    @property
    def title(self) -> str: ...

    @property
    def min_size(self) -> int: ...

    @property
    def max_size(self) -> int: ...

    @property
    def default_size(self) -> int: ...

    @property
    def expressions(self) -> Sequence[str]: ...

    @property
    def gestures(self) -> Sequence[str]: ...

    @property
    def stories(self) -> Sequence[str]: ...


@runtime_checkable
class PixelFrameProtocol(Protocol):
    """像素帧渲染数据协议。"""

    @property
    def size(self) -> int: ...

    @property
    def palette(self) -> Sequence[Sequence[int]]: ...

    @property
    def xterm(self) -> Sequence[int]: ...

    @property
    def pixels(self) -> bytes | Sequence[int]: ...

    @property
    def offset(self) -> tuple[int, int]: ...

    @property
    def pivot2(self) -> tuple[int, int]: ...

    @property
    def headroom(self) -> int: ...

    @property
    def mood(self) -> str: ...


@runtime_checkable
class MascotSlotProvider(Protocol):
    """角色装饰插槽提供方协议。"""

    @property
    def descriptor(self) -> SlotDescriptorProtocol: ...

    def advance(self, dt_ms: int) -> Any: ...

    def render(self, size: int) -> PixelFrameProtocol: ...

    def play_entrance(self, payload: Mapping[str, Any] | None = None) -> Any: ...

    def interact(self, action: str = "click", payload: Mapping[str, Any] | None = None) -> Any: ...

    def react(self, event_kind: str, payload: Mapping[str, Any] | None = None) -> Any: ...

    def reset_idle(self) -> Any: ...


@dataclass(frozen=True)
class SlotLoadReport:
    """插槽探测与加载结果。

    :param slot: 目标插槽名称。
    :param discovered: 发现的入口标识列表。
    :param provider: 成功加载的插槽提供方实例，未加载时为 ``None``。
    :param title: 已加载提供方的展示标题，未加载时为空字符串。
    :param reason: 加载失败时的错误摘要，正常加载或未发现入口时为空字符串。
    """

    slot: str
    discovered: tuple[str, ...]
    provider: MascotSlotProvider | None
    title: str = ""
    reason: str = ""


def _select_group_entries(raw: Any) -> Iterable[Any]:
    if isinstance(raw, Mapping):
        return raw.get(TUI_SLOT_GROUP, ())
    select = getattr(raw, "select", None)
    if callable(select):
        return select(group=TUI_SLOT_GROUP)
    return raw


def discover_slot_entry_points(
    slot: str = MASCOT_SLOT,
    *,
    entry_points_fn: Callable[..., Any] | None = None,
) -> tuple[Any, ...]:
    """发现为指定插槽声明的 entry points。

    :param slot: 插槽名称，默认为 ``mascot``。
    :param entry_points_fn: 可注入的入口查询函数，默认使用 ``importlib.metadata.entry_points``。
    :return: 匹配插槽名称的入口对象元组。
    """
    lookup = importlib.metadata.entry_points if entry_points_fn is None else entry_points_fn
    try:
        raw = lookup(group=TUI_SLOT_GROUP)
    except TypeError:
        raw = _select_group_entries(lookup())
    matched: list[Any] = []
    for entry_point in raw:
        group = getattr(entry_point, "group", None)
        if group is not None and group != TUI_SLOT_GROUP:
            continue
        if getattr(entry_point, "name", None) == slot:
            matched.append(entry_point)
    return tuple(matched)


def _entry_point_label(entry_point: Any) -> str:
    value = getattr(entry_point, "value", None)
    if value:
        return str(value)
    name = getattr(entry_point, "name", None)
    if name:
        return str(name)
    return str(entry_point)


def _accepts_seed(factory: Callable[..., Any]) -> bool | None:
    try:
        signature = inspect.signature(factory)
    except (TypeError, ValueError):
        return None
    for parameter in signature.parameters.values():
        if parameter.kind is inspect.Parameter.VAR_KEYWORD:
            return True
        if parameter.name == "seed" and parameter.kind in (
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            inspect.Parameter.KEYWORD_ONLY,
        ):
            return True
    return False


def _instantiate_provider(factory: Any, *, seed: int) -> Any:
    if not callable(factory):
        return factory
    accepts_seed = _accepts_seed(factory)
    if accepts_seed is False:
        return factory()
    try:
        return factory(seed=seed)
    except TypeError as error:
        if accepts_seed is None or "seed" in str(error):
            return factory()
        raise


def _has_minimal_interface(provider: Any) -> bool:
    return (
        getattr(provider, "descriptor", None) is not None
        and callable(getattr(provider, "advance", None))
        and callable(getattr(provider, "render", None))
    )


def probe_mascot_slot(
    *,
    seed: int | None = None,
    entry_points_fn: Callable[..., Any] | None = None,
) -> SlotLoadReport:
    """探测并尝试加载 ``mascot`` 插槽提供方。

    :param seed: 传递给提供方工厂函数的随机种子，为 ``None`` 时自动生成随机种子。
    :param entry_points_fn: 可注入的入口查询函数，默认使用 ``importlib.metadata.entry_points``。
    :return: 包含发现列表、提供方实例与失败摘要的报告对象。
    """
    resolved_seed = secrets.randbits(31) if seed is None else int(seed)
    try:
        entry_points = discover_slot_entry_points(MASCOT_SLOT, entry_points_fn=entry_points_fn)
    except Exception as error:  # noqa: BLE001 - 入口发现异常不得影响界面启动。
        _logger.debug("Mascot slot discovery failed: %s", error)
        return SlotLoadReport(
            slot=MASCOT_SLOT,
            discovered=(),
            provider=None,
            reason=f"{type(error).__name__}: {error}",
        )

    discovered = tuple(_entry_point_label(item) for item in entry_points)
    if not entry_points:
        return SlotLoadReport(slot=MASCOT_SLOT, discovered=(), provider=None)

    errors: list[str] = []
    for entry_point in entry_points:
        label = _entry_point_label(entry_point)
        try:
            loaded = entry_point.load()
            provider = _instantiate_provider(loaded, seed=resolved_seed)
            if not _has_minimal_interface(provider):
                errors.append(i18n.t("cli.tui.slots.missing_interface", label=label))
                continue
            descriptor = provider.descriptor
            title = str(getattr(descriptor, "title", "") or getattr(descriptor, "provider_id", "") or label)
            return SlotLoadReport(
                slot=MASCOT_SLOT,
                discovered=discovered,
                provider=provider,
                title=title,
                reason="",
            )
        except Exception as error:  # noqa: BLE001 - 外部提供方加载失败不得中断界面运行。
            _logger.debug("Mascot slot load failed for %s: %s", label, error)
            errors.append(f"{label}: {type(error).__name__}: {error}")

    return SlotLoadReport(
        slot=MASCOT_SLOT,
        discovered=discovered,
        provider=None,
        title="",
        reason="; ".join(errors),
    )


def load_mascot_slot(
    *,
    seed: int | None = None,
    entry_points_fn: Callable[..., Any] | None = None,
) -> MascotSlotProvider | None:
    """加载可用的 ``mascot`` 插槽提供方。未发现或加载失败时返回 ``None``。

    :param seed: 传递给提供方工厂函数的随机种子，为 ``None`` 时自动生成随机种子。
    :param entry_points_fn: 可注入的入口查询函数，默认使用 ``importlib.metadata.entry_points``。
    :return: 插槽提供方实例，无可用提供方时为 ``None``。
    """
    return probe_mascot_slot(seed=seed, entry_points_fn=entry_points_fn).provider
