"""pytest 的根目录 conftest，负责初始化测试环境并注册 akari 的 pytest 插件。

测试框架要求 `AKARI_CONFIG_PATH`、`AKARI_UNION_MERGE_LOGS_PATH` 与语言快照缓存目录在任何
`akaribot.core.*` 导入之前生效（参见 `akaribot/testing/runner.py` 的引导函数）。

`akaribot.core.constants` 在导入阶段即由 `akaribot.core.paths` 固定配置目录与合并日志目录，
`akaribot.core.config` 在导入阶段还会执行配置版本迁移。引导逻辑不能放入 pytest 插件模块，
因为 `-p` 与 entry-point 插件会先于 conftest 导入。

用例的收集与执行参见 `akaribot/testing/pytest_plugin.py`，pytest 仅作为该框架的第二个前端。
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# 导入 tester 并初始化测试环境，必须早于任何 akaribot.core.* 导入（原因参见模块说明）。
from tester import prepare_test_environment  # noqa: E402

prepare_test_environment()

import pytest  # noqa: E402

from akaribot.testing.pytest_plugin import (  # noqa: E402
    PytestTester,
    prepare_runtime,
    run_in_session_loop,
)

pytest_plugins = ["akaribot.testing.pytest_plugin"]


@pytest.fixture
def tester():
    """纯 pytest 风格用例的运行器，子测试失败直接判定为用例失败。"""
    yield PytestTester("pytest")


@pytest.fixture
def fresh_db():
    """在单个测试内重建内存数据库与模块注册表。"""
    run_in_session_loop(prepare_runtime())
