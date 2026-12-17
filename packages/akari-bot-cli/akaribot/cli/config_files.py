"""实例配置文件定位、占位符统计与外部编辑器解析。"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

# config.toml 同时保存 config 与 secret 2 段，其余配置表对应同名文件。
FILE_BY_TABLE: dict[str, str] = {"config": "config.toml", "secret": "config.toml"}
CONFIG_SUBDIRS: tuple[str, ...] = ("", "modules", "adapters", "core")
PLACEHOLDER_PATTERN = re.compile(r"<Replace me[^>]*>")


def base_table_name(table: str) -> str:
    """将配置表引用规范化为所属文件的基础配置表名。

    :param table: 配置表名，可为 ``secret`` 或包含 ``_secret`` 后缀的密钥表名。
    :return: 基础配置表名。
    """
    if table == "secret":
        return "config"
    if table.endswith("_secret"):
        return table.removesuffix("_secret")
    return table


def config_file(instance_root: Path | str, table: str) -> Path:
    """定位配置表对应的文件路径。

    :param instance_root: 实例根目录。
    :param table: 配置表名或密钥表名。
    :return: 配置文件路径，文件尚未创建时返回配置根目录下的目标位置。
    """
    base = Path(instance_root) / "config"
    stem = base_table_name(table)
    name = FILE_BY_TABLE.get(stem, f"{stem}.toml")
    for sub in CONFIG_SUBDIRS:
        candidate = base / sub / name if sub else base / name
        if candidate.is_file():
            return candidate
    return base / name


def editor_setting(env: Mapping[str, str] | None = None) -> str:
    """返回外部编辑器命令文本。

    :param env: 环境变量映射，省略时读取 ``os.environ``。
    :return: ``VISUAL`` 或 ``EDITOR`` 的取值，均为空时返回当前平台默认命令。
    """
    source = os.environ if env is None else env
    chosen = source.get("VISUAL") or source.get("EDITOR")
    if chosen:
        return chosen
    if sys.platform.startswith("win"):
        return "notepad"
    return "open" if sys.platform == "darwin" else "xdg-open"


def editor_argv(env: Mapping[str, str] | None = None) -> list[str] | None:
    """将外部编辑器命令拆分为参数列表。

    :param env: 环境变量映射，省略时读取 ``os.environ``。
    :return: 命令参数列表。引号不配对或首个命令不可执行时返回 ``None``。
    """
    try:
        parts = shlex.split(editor_setting(env))
    except ValueError:
        return None
    if not parts or shutil.which(parts[0]) is None:
        return None
    return parts


def count_placeholders(paths: Sequence[Path]) -> int:
    """统计配置文件中的待填写占位符数量。

    :param paths: 配置文件路径序列。
    :return: 匹配的占位符总数。
    """
    total = 0
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        total += len(PLACEHOLDER_PATTERN.findall(text))
    return total
