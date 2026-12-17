"""Parser 入口 Hook 的类型化结果。"""

from __future__ import annotations

from enum import StrEnum

from attrs import define, field

from akaribot.core.builtins.message.chain import MessageChain


class HookResult:
    """入口 Hook 返回值的基类。"""


@define
class Continue(HookResult):
    """继续后续 Hook 与默认流程。"""

    data: dict = field(factory=dict)


@define
class RewriteTrigger(HookResult):
    """提交新的触发文本并继续当前入口的后续 Hook。"""

    trigger_msg: str


class StopScope(StrEnum):
    """``Stop`` 的作用域。"""

    CANDIDATE = "candidate"
    MESSAGE = "message"


@define
class Stop(HookResult):
    """请求拒绝结果，用于停止当前候选组件或整条消息的处理。

    :param message: 可选的用户可见提示，由 parser 统一发送。
    :param scope: ``candidate`` 停止当前命令或正则候选，``message`` 停止整条消息处理。
    :param data: 供后续策略或观察入口使用的附加数据。
    """

    message: MessageChain | None = field(
        default=None,
        converter=lambda value: MessageChain.assign(value) if value is not None else None,
    )
    scope: StopScope = StopScope.CANDIDATE
    data: dict = field(factory=dict)


@define
class RecoveryProposal(HookResult):
    """恢复建议结果，由核心恢复协调器处理，模块不得直接调用 parser 私有函数。

    :param trigger_msg: 建议重写后的触发文本，缺少前缀时由核心补充前缀。
    :param command_first_word: 建议的模块名称。
    :param display: 展示给用户的命令文本（不包含前缀）。
    :param data: 额外上下文。
    """

    trigger_msg: str
    command_first_word: str
    display: str | None = None
    data: dict = field(factory=dict)


@define
class Handled(HookResult):
    """错误与恢复入口专用结果，表示该 Hook 已处理并跳过默认错误提示。"""

    data: dict = field(factory=dict)


def normalize_result(raw: object) -> HookResult:
    """将 Hook 返回值规范化为类型化结果，``None`` 视为 Continue。"""
    if raw is None:
        return Continue()
    if isinstance(raw, HookResult):
        return raw
    raise TypeError(f"Invalid parser hook result type: {type(raw)!r}")


__all__ = [
    "HookResult",
    "Continue",
    "RewriteTrigger",
    "Stop",
    "StopScope",
    "RecoveryProposal",
    "Handled",
    "normalize_result",
]
