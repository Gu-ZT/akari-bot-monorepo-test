"""机器人内置基于 ``loguru`` 的日志工具。"""

import re
import sys
import traceback

from loguru import logger

from akaribot.core.constants.path import logs_path

bot_name = re.split(r"[/\\]", sys.path[0])[-1]

args = sys.argv
if "subprocess" in args:
    bot_name = args[-1]


def _read_debug_flag() -> bool:
    from akaribot.core.builtins.config.interface import get_source

    try:
        return bool(get_source().get("debug", False, bool, False, "config"))
    except Exception:
        return False


def basic_logger_format(bot_name: str):
    return (
        f"<cyan>[{bot_name.upper()}]</cyan>"
        "<yellow>[{name}:{function}:{line}]</yellow>"
        "<green>[{time:YYYY-MM-DD HH:mm:ss}]</green>"
        "<level>[{level}]:{message}</level>"
    )


class LoggingLogger:
    """兼容标准库 ``logging.Logger`` 的项目日志类。"""

    def __init__(self, name):

        self.log = logger
        self.trace = logger.trace
        """跟踪信息，用于详细调试。启用 ``debug`` 配置项后仅在控制台输出，用于开发与故障排查。"""
        self.debug = logger.debug
        """调试信息，记录程序执行的细节和状态变化。启用 ``debug`` 配置项后在控制台输出。"""
        self.info = logger.info
        """常规信息，记录程序的正常运行状态。"""
        self.success = logger.success
        """成功信息，记录任务完成的情况。"""
        self.warning = logger.warning
        """警告信息，记录存在潜在风险但程序仍可继续运行的情况。"""
        self.error = logger.error
        """错误信息，记录产生错误或异常等必须及时处理的情况。"""
        self.critical = logger.critical
        """严重错误信息，记录可能导致程序崩溃的情况。"""

    def rename(self, name, export=True, debug: bool | None = None):
        try:
            logger.remove(0)
        except ValueError:
            # 默认日志处理器不存在时忽略该异常。
            pass
        debug_enabled = _read_debug_flag() if debug is None else bool(debug)
        self.log = logger.bind(name=name)
        self.log.add(
            sys.stdout,
            format=basic_logger_format(name),
            level="TRACE" if debug_enabled else "INFO",
            colorize=True,
            filter=lambda record: record["extra"].get("name") == name,
        )
        if export:
            logs_path.mkdir(parents=True, exist_ok=True)
            self.log.add(
                sink=logs_path / f"{name}_debug_{{time:YYYY-MM-DD}}.log",
                format=basic_logger_format(name),
                rotation="00:00",
                retention="1 day",
                level="DEBUG",
                filter=lambda record: record["level"].name == "DEBUG" and record["extra"].get("name") == name,
                encoding="utf8",
            )
            self.log.add(
                sink=logs_path / f"{name}_{{time:YYYY-MM-DD}}.log",
                format=basic_logger_format(name),
                rotation="00:00",
                retention="10 days",
                level="INFO",
                encoding="utf8",
                filter=lambda record: record["extra"].get("name") == name,
            )
        self.trace = self.log.trace
        self.debug = self.log.debug
        self.info = self.log.info
        self.success = self.log.success
        self.warning = self.log.warning
        self.error = self.log.error
        self.critical = self.log.critical

    def exception(self, message: str | None = None):
        if message:
            self.error(f"{message}\n{traceback.format_exc()}")
        else:
            self.error(traceback.format_exc())


Logger = LoggingLogger(bot_name)
