"""TUI 当前实例的共享状态。

各页数据源在读取时解析实例根目录，使实例切换对后续读取生效。
"""

from __future__ import annotations

from pathlib import Path

from akaribot.cli.instance import resolve_instance_root

_active_root: Path | None = None


def active_root() -> Path | None:
    """返回界面当前选中的实例根目录。尚未选择时为 ``None``。"""
    return _active_root


def set_active_root(root: Path | str | None) -> None:
    """设置界面当前操作的实例。

    :param root: 实例根目录。``None`` 表示恢复自动定位。
    """
    global _active_root
    _active_root = Path(root).expanduser().resolve() if root is not None else None


def resolve_root_optional(
    explicit: Path | str | None = None,
    *,
    start: Path | str | None = None,
) -> Path | None:
    """按统一优先级解析实例根目录，未定位到实例时返回 ``None``。

    优先级依次为明确指定的路径、界面当前选中的实例、环境变量与向上查找结果以及注册表默认实例。

    :param explicit: 构造数据源时明确指定的实例根目录。
    :param start: 自动向上查找时的起点目录，默认为当前工作目录。
    :return: 实例根目录绝对路径，未定位到时为 ``None``。
    """
    if explicit is not None:
        return Path(explicit).expanduser().resolve()
    found = active_root()
    if found is not None:
        return found
    origin = Path(start) if start is not None else None
    return resolve_instance_root(origin)


def resolve_root(explicit: Path | str | None = None) -> Path:
    """按优先级解析实例根目录，未定位到实例时回退至当前工作目录。

    :param explicit: 构造数据源时明确指定的实例根目录。
    :return: 实例根目录绝对路径。
    """
    found = resolve_root_optional(explicit)
    if found is not None:
        return found
    return Path.cwd().resolve()
