"""TUI 调用 CLI 子进程的兼容导出入口。

具体实现位于 :mod:`akaribot.cli.invocation`。
"""

from __future__ import annotations

from akaribot.cli.invocation import CLI_BIN_ENV, INSTANCE_DIR_ENV, cli_argv, cli_env

__all__ = ["CLI_BIN_ENV", "INSTANCE_DIR_ENV", "cli_argv", "cli_env"]
