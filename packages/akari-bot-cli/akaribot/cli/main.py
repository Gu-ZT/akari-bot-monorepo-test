"""CLI 入口，负责注册全部子命令。

命令实现位于 :mod:`akaribot.cli.commands` 下，各自导出一个 Typer 子应用，该模块负责统一注册。
实例操作一律通过 :class:`akaribot.cli.instance.Instance` 执行。
"""

from collections.abc import Callable, Iterator, Mapping, MutableMapping
import importlib
from importlib import metadata
from pathlib import Path
from typing import Any

import typer
from typer.core import TyperCommand, TyperGroup
from typer.main import get_group_from_info
from typer.models import TyperInfo

from akaribot.cli import __version__, i18n

# 子命令按展示顺序声明，仅在命中命令或文档采集遍历命令映射时按需导入模块。
_LAZY_SUBCOMMANDS: tuple[tuple[str, str, str | None, str], ...] = (
    ("init", "akaribot.cli.commands.init", "cli.init.help", ""),
    ("run", "akaribot.cli.commands.run", "cli.run.help", ""),
    ("service", "akaribot.cli.commands.service", "cli.service.help", ""),
    ("test", "akaribot.cli.commands.test", "cli.test.help", ""),
    ("module", "akaribot.cli.commands.module", "cli.module.help", ""),
    ("config", "akaribot.cli.commands.config", "cli.config.help", ""),
    ("db", "akaribot.cli.commands.db", "cli.db.help", ""),
    ("instance", "akaribot.cli.commands.instance", "cli.instance_cmd.help", ""),
    ("adapter", "akaribot.cli.commands.adapter", "cli.adapter.help", ""),
    ("venv", "akaribot.cli.commands.venv", "cli.venv.help", ""),
    ("workspace", "akaribot.cli.commands.workspace", "cli.workspace.help", ""),
    ("doctor", "akaribot.cli.commands.doctor", "cli.doctor.help", ""),
    ("docs", "akaribot.cli.commands.docs", "cli.docs.help", ""),
    ("new", "akaribot.cli.commands.new", "cli.new.help", ""),
    ("tui", "akaribot.cli.commands.tui", "cli.tui_cmd.help", ""),
    ("logs", "akaribot.cli.commands.logs", "cli.logs.help", ""),
    ("migrate", "akaribot.cli.commands.migrate", "cli.migrate.help", ""),
)
_LAZY_SPEC_BY_NAME: dict[str, tuple[str, str | None, str]] = {
    name: (module_path, help_key, literal_help) for name, module_path, help_key, literal_help in _LAZY_SUBCOMMANDS
}
_ROOT_HELP_KEY = "cli.app.help"
_OPTION_HELP_KEYS: dict[str, str] = {
    "version": "cli.app.version",
    "lang": "cli.common.lang_option",
}

DIST_NAME = "akari-bot-cli"
# 无子命令时的退出码。click 8.2 及以上版本将 no_args_is_help 实现为 NoArgsIsHelpError，表示参数不足。
# 此处沿用退出码 2，并将帮助文本保留在标准输出通道。
NO_COMMAND_EXIT_CODE = 2


def version_string() -> str:
    """返回 CLI 版本号。

    版本号以包 metadata 为唯一来源，``pyproject.toml`` 仅需维护一处。包内常量与 ``pyproject.toml``
    的一致性由 ``.agents/scripts/lint_versions.py`` 的 V5 规则校验。

    用 Nuitka onefile 打包后，``.dist-info`` 可能未随产物保留，查询会抛出 ``PackageNotFoundError``
    或发生其他读取异常。此时统一回退至包内常量，仍无法获取时返回 ``unknown``。

    :return: 版本号字符串。
    """
    try:
        return metadata.version(DIST_NAME)
    except Exception:  # noqa: BLE001 - 回退必须覆盖用 Nuitka 打包后产物的全部 metadata 读取失败。
        return __version__ or "unknown"


def _version_callback(value: bool) -> None:
    # click 先解析参数再判定子命令。此处必须声明为 eager，否则 `akaribot --version` 会被 `Missing command.` 拦截。
    # `--help` 同为 eager，两者同时指定时按命令行先后顺序生效，均以退出码 0 退出。
    if value:
        typer.echo(version_string())
        raise typer.Exit()


class _LazyCommandMap(MutableMapping[str, Any]):
    def __init__(self, loader: Callable[[str], Any], initial: Mapping[str, Any] | None = None) -> None:
        self._loader = loader
        self._loaded: dict[str, Any] = dict(initial or {})
        self._order: list[str] = list(dict.fromkeys((*_LAZY_SPEC_BY_NAME, *self._loaded)))

    def is_loaded(self, name: str) -> bool:
        return name in self._loaded

    def __getitem__(self, key: str) -> Any:
        if key in self._loaded:
            return self._loaded[key]
        if key in _LAZY_SPEC_BY_NAME:
            command = self._loader(key)
            self._loaded[key] = command
            return command
        raise KeyError(key)

    def __setitem__(self, key: str, value: Any) -> None:
        if key not in self._order:
            self._order.append(key)
        self._loaded[key] = value

    def __delitem__(self, key: str) -> None:
        if key not in self._order:
            raise KeyError(key)
        self._order.remove(key)
        self._loaded.pop(key, None)

    def __iter__(self) -> Iterator[str]:
        return iter(self._order)

    def __len__(self) -> int:
        return len(self._order)

    def __contains__(self, key: object) -> bool:
        return isinstance(key, str) and key in self._order


class _LazyTyperGroup(TyperGroup):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._formatting_help = False
        self._lazy_commands = _LazyCommandMap(self._load_subcommand, self.commands)
        self.commands = self._lazy_commands

    def _load_subcommand(self, cmd_name: str) -> Any:
        module_path, _, _ = _LAZY_SPEC_BY_NAME[cmd_name]
        module = importlib.import_module(module_path)
        return get_group_from_info(
            TyperInfo(module.app, name=cmd_name),
            pretty_exceptions_short=app.pretty_exceptions_short,
            suggest_commands=self.suggest_commands,
            rich_markup_mode=self.rich_markup_mode,
        )

    def _help_stub(self, cmd_name: str) -> TyperCommand:
        _, help_key, literal_help = _LAZY_SPEC_BY_NAME[cmd_name]
        help_text = i18n.t(help_key) if help_key else literal_help
        return TyperCommand(name=cmd_name, help=help_text, rich_markup_mode=self.rich_markup_mode)

    def list_commands(self, ctx: Any) -> list[str]:
        # 仅返回有序命令名称，避免基类遍历 commands.items() 触发全量导入。
        return list(self._lazy_commands)

    def get_command(self, ctx: Any, cmd_name: str) -> Any:
        if self._formatting_help and cmd_name in _LAZY_SPEC_BY_NAME and not self._lazy_commands.is_loaded(cmd_name):
            return self._help_stub(cmd_name)
        return self._lazy_commands.get(cmd_name)

    def _ensure_localized_help(self) -> None:
        # 延迟至渲染帮助时再解析文案，避免 `--version` 等路径在导入阶段加载底层 i18n 快照。
        self.help = i18n.t(_ROOT_HELP_KEY)
        for param in self.params:
            help_key = _OPTION_HELP_KEYS.get(getattr(param, "name", "") or "")
            if help_key:
                param.help = i18n.t(help_key)

    def get_help(self, ctx: Any) -> str:
        self._ensure_localized_help()
        return super().get_help(ctx)

    def get_short_help_str(self, limit: int = 45) -> str:
        self._ensure_localized_help()
        return super().get_short_help_str(limit=limit)

    def format_help(self, ctx: Any, formatter: Any) -> None:
        self._ensure_localized_help()
        self._formatting_help = True
        try:
            super().format_help(ctx, formatter)
        finally:
            self._formatting_help = False


app = typer.Typer(
    name="akaribot",
    cls=_LazyTyperGroup,
    help="",
    # 禁用 click 的 no_args_is_help，避免 click 8.2 及以上版本通过异常面板输出帮助文本。
    # 无参数调用由下方回调直接输出帮助，确保输出通道与退出码可控。
    no_args_is_help=False,
    add_completion=False,
)


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version: bool = typer.Option(False, "--version", callback=_version_callback, is_eager=True, help=""),
    lang: str | None = typer.Option(None, "--lang", help=""),
) -> None:
    """AkariBot 实例管理工具。"""
    i18n.set_locale(lang)
    if ctx.invoked_subcommand is not None:
        return
    # 在交互终端中无参数调用时直接进入界面，无可用实例时引导初始化。
    # 在管道、CI 或重定向等非终端环境中直接输出帮助文本，避免界面启动失败。
    if not _tui_available():
        typer.echo(ctx.get_help())
        raise typer.Exit(code=NO_COMMAND_EXIT_CODE)
    if _ensure_instance(lang) is None:
        raise typer.Exit(code=NO_COMMAND_EXIT_CODE)
    from akaribot.cli.commands.tui import run_interactive

    run_interactive()


def _tui_available() -> bool:
    from akaribot.cli.invocation import is_interactive_terminal

    # 界面需要读取按键并绘制全屏内容，在管道与重定向环境下不可用。
    return is_interactive_terminal()


def _ensure_instance(lang: str | None) -> Path | None:
    # 初始化直接复用 `akaribot init` 的命令实现与交互问答流程，避免重复提问。
    # 确认取消或初始化失败时返回 `None`。
    from akaribot.cli.instance import resolve_instance_root

    # 在实例目录之外时使用注册表中的默认实例，已记录默认实例时直接沿用。
    found = resolve_instance_root()
    if found is not None:
        return found
    from akaribot.cli.commands.init import init

    typer.confirm(i18n.t("cli.main.init_confirm", root=Path.cwd()), abort=True)
    init(Path.cwd(), locale=lang)
    found = resolve_instance_root()
    if found is None:
        typer.echo(i18n.t("cli.main.init_failed"), err=True)
    return found


if __name__ == "__main__":
    app()
