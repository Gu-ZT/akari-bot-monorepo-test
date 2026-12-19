import re
from typing import Callable

from apscheduler.triggers.combining import AndTrigger, OrTrigger
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger
from attrs import define, field

from akaribot.core.builtins.parser.args import Template
from akaribot.core.builtins.types import MessageElement
from akaribot.core.logger import Logger
from akaribot.core.utils.func import convert_list


class ModuleMeta:
    pass


@define
class CommandMeta(ModuleMeta):
    """命令的元数据。"""

    # 注册组件时必定传入处理函数，默认值仅为满足 attrs 的字段顺序要求。
    function: Callable = field(default=None)
    command_template: list[Template] = field(default=[], converter=convert_list)
    options_desc: dict | None = None
    required_admin: bool = False
    required_superuser: bool = False
    required_base_superuser: bool = False
    available_without_enable: bool = False
    available_for: list = field(default=["*"], converter=convert_list)
    exclude_from: list = field(default=[], converter=convert_list)
    load: bool = True
    parallel: bool = False
    priority: int = 1


@define
class RegexMeta(ModuleMeta):
    function: Callable = field(default=None)
    pattern: str | re.Pattern | None = None
    mode: str | None = None
    desc: str | None = None
    required_admin: bool = False
    required_superuser: bool = False
    required_base_superuser: bool = False
    available_for: list = field(default=["*"], converter=convert_list)
    exclude_from: list = field(default=[], converter=convert_list)
    flags: re.RegexFlag = re.NOFLAG
    load: bool = True
    logging: bool = True
    show_typing: bool = True
    text_only: bool = True
    element_filter: tuple[type[MessageElement], ...] | None = None
    trigger_once_startup: bool = False
    skip_long_message_confirm: bool = False
    # 在注册阶段预编译正则模式，避免每条消息都在 re 模块的全局缓存中重复查询。
    compiled: re.Pattern | None = field(default=None, init=False, repr=False, eq=False)

    def __attrs_post_init__(self):
        if isinstance(self.pattern, re.Pattern):
            if self.flags:
                # 已编译的模式无法再附加 flags，如果附加则会在后续每次匹配中抛出异常。
                Logger.warning(f"Regex {self.pattern.pattern} is already compiled, the given flags are ignored.")
            self.compiled = self.pattern
        elif self.pattern is not None:
            self.compiled = re.compile(self.pattern, self.flags)


@define
class ScheduleMeta(ModuleMeta):
    trigger: AndTrigger | OrTrigger | DateTrigger | CronTrigger | IntervalTrigger
    function: Callable = field(default=None)


@define
class HookMeta(ModuleMeta):
    """模块 Hook 元数据。"""

    function: Callable = field(default=None)
    name: str | None = None
    # 入口订阅字段，带名称的 Hook 保持默认值即可。
    point: str | None = None
    priority: int = 100
    available_for: list = field(default=["*"], converter=convert_list)
    exclude_from: list = field(default=[], converter=convert_list)
    load: bool = True
    # 单次最长执行时间，单位为秒，传入 <= 0 时不限制执行时间。
    timeout: float = 5.0
    # server 作用域跳过场景的 `enabled_modules` 检查，仍受全局停用状态与平台范围限制。
    server_scope: bool = False


@define
class EventMeta(ModuleMeta):
    function: Callable = field(default=None)
    name: str = ""
    available_for: list = field(default=["*"], converter=convert_list)
    exclude_from: list = field(default=[], converter=convert_list)
    load: bool = True


__all__ = ["ModuleMeta", "CommandMeta", "RegexMeta", "ScheduleMeta", "HookMeta", "EventMeta"]
