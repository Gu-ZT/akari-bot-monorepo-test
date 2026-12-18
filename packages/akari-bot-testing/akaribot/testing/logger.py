import os
import sys
import traceback
from pathlib import Path

from loguru import logger

from akaribot.core.config.base import CoreConfig

test_log_path = Path("test_result.log")

if os.path.exists(test_log_path):
    try:
        os.unlink(test_log_path)
    except OSError:
        # 并发运行的测试进程可能正在占用该文件，此时保留已有文件并继续追加写入。
        pass


class TestLoggingLogger:
    def __init__(self, name: str):
        self.log = logger.bind(name=name)

        def record_filter(record):
            return record["extra"].get("name") == name

        self.log.add(
            sys.stdout,
            format="<level>{message}</level>",
            level="TRACE" if CoreConfig.debug else "INFO",
            colorize=True,
            filter=record_filter,
        )
        self.log.add(
            sink=test_log_path,
            format="<level>{message}</level>",
            level="INFO",
            filter=record_filter,
            encoding="utf8",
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


# 测试框架各模块共用该输出通道。重复构造会重复注册处理器，导致同一行日志输出 2 次。
TEST_LOGGER = TestLoggingLogger("TEST")
