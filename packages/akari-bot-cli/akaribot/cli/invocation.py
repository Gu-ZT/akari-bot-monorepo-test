"""CLI 子进程自调用入口与交互终端检测。

打包后的可执行文件直接接受子命令，源码环境使用当前解释器的模块入口。
"""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Mapping
from pathlib import Path

# 覆盖 CLI 可执行文件路径的环境变量，供自检与打包后的产物使用。
CLI_BIN_ENV = "AKARIBOT_CLI_BIN"
INSTANCE_DIR_ENV = "AKARI_INSTANCE_DIR"


def is_interactive_terminal() -> bool:
    """判断标准输入与标准输出是否连接交互终端。"""
    return bool(sys.stdin.isatty() and sys.stdout.isatty())


def cli_argv(*args: str) -> list[str]:
    """构造调用当前 CLI 的命令参数列表。

    :param args: 子命令及其参数。
    :return: 可直接传入 :mod:`subprocess` 的参数列表。
    """
    override = os.environ.get(CLI_BIN_ENV)
    if override:
        return [override, *args]
    frozen = bool(getattr(sys, "frozen", False)) or "__compiled__" in globals()
    if frozen:
        return [sys.executable, *args]
    return [sys.executable, "-m", "akaribot.cli.main", *args]


def cli_env(root: Path | str, *, extra: Mapping[str, str] | None = None) -> dict[str, str]:
    """构造包含实例根目录与 UTF-8 输出编码的子进程环境变量。

    :param root: 实例根目录。
    :param extra: 额外覆盖的环境变量。
    :return: 子进程环境变量映射。
    """
    env = dict(os.environ)
    env[INSTANCE_DIR_ENV] = str(root)
    env["AKARI_CONFIG_PATH"] = str(Path(root).expanduser().resolve() / "config")
    env.pop("AKARI_CONFIG_READONLY", None)
    # 子进程输出包含中文与 JSON，统一设置 UTF-8 编码，避免 Windows 控制台代码页导致解码失败。
    env["PYTHONIOENCODING"] = "utf-8"
    # 子进程以管道运行时无法读取终端宽度，原样传递当前列宽以便表格按实际窗口排版。
    if not env.get("COLUMNS"):
        columns = shutil.get_terminal_size(fallback=(0, 0)).columns
        if columns > 0:
            env["COLUMNS"] = str(columns)
    if extra:
        env.update(extra)
    return env
