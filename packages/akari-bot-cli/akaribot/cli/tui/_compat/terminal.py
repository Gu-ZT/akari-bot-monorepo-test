"""终端运行环境及图形与交互能力探测。"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator

from akaribot.cli import i18n
from akaribot.cli.invocation import is_interactive_terminal


class TerminalCapability:
    """终端能力的检测结果。"""

    def __init__(self, name: str, available: bool, detail: str) -> None:
        self.name = name
        self.available = available
        self.detail = detail

    def __str__(self) -> str:
        state = i18n.t("cli.tui.selfcheck.available" if self.available else "cli.tui.selfcheck.unavailable")
        return i18n.t("cli.tui.selfcheck.capability", name=self.name, state=state, detail=self.detail)


def terminal_capabilities() -> Iterator[TerminalCapability]:
    """读取当前终端的环境信息及可用能力。"""
    yield TerminalCapability(
        i18n.t("cli.tui.selfcheck.cap_interactive"),
        is_interactive_terminal(),
        f"stdin.isatty={sys.stdin.isatty()} stdout.isatty={sys.stdout.isatty()}",
    )
    yield TerminalCapability(
        i18n.t("cli.tui.selfcheck.cap_os"),
        True,
        f"{sys.platform} {os.environ.get('TERM') or i18n.t('cli.tui.selfcheck.term_unset')}",
    )
    yield TerminalCapability(
        i18n.t("cli.tui.selfcheck.cap_term_program"),
        bool(os.environ.get("TERM_PROGRAM")),
        os.environ.get("TERM_PROGRAM") or i18n.t("cli.tui.selfcheck.term_program_unset"),
    )
    yield TerminalCapability(
        i18n.t("cli.tui.selfcheck.cap_colorterm"),
        bool(os.environ.get("COLORTERM")),
        os.environ.get("COLORTERM") or i18n.t("cli.tui.selfcheck.not_set"),
    )
    yield TerminalCapability(
        i18n.t("cli.tui.selfcheck.cap_tmux"),
        bool(os.environ.get("TMUX")),
        os.environ.get("TMUX") or i18n.t("cli.tui.selfcheck.not_in_tmux"),
    )
    yield TerminalCapability(
        i18n.t("cli.tui.selfcheck.cap_ssh"),
        bool(os.environ.get("SSH_CONNECTION")),
        os.environ.get("SSH_CONNECTION") or i18n.t("cli.tui.selfcheck.not_ssh"),
    )
    frozen = bool(getattr(sys, "frozen", False)) or "__compiled__" in globals()
    yield TerminalCapability(
        i18n.t("cli.tui.selfcheck.cap_frozen"),
        frozen,
        i18n.t("cli.tui.selfcheck.frozen_flag" if frozen else "cli.tui.selfcheck.source_run"),
    )
