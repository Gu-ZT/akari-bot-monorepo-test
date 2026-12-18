"""核心 Bot 单例的延迟访问器，避免核心子系统之间产生顶层循环导入。"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from akaribot.core.builtins.bot import Bot


def get_bot() -> type[Bot]:
    """按需导入并返回 Bot 类。"""
    from akaribot.core.builtins.bot import Bot as _Bot

    return _Bot


__all__ = ["get_bot"]
