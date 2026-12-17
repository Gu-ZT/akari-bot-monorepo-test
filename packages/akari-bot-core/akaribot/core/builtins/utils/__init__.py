"""内置工具模块，提供命令前缀和确认词等系统级配置。"""

from akaribot.core.config.base import CoreConfig
from akaribot.core.constants.default import (
    confirm_command_default,
    command_prefix_default,
)
from akaribot.core.utils.func import unique_list


# 从配置加载并去重，固定附加 ⭕ 作为通用确认符号。
confirm_command = unique_list(filter(str.strip, CoreConfig.confirm_command) or confirm_command_default) + ["⭕"]

command_prefix = unique_list(filter(str.strip, CoreConfig.command_prefix) or command_prefix_default)

__all__ = ["confirm_command", "command_prefix"]
