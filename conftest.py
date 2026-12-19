"""pytest 根目录配置模块，负责初始化测试环境并注册 AkariBot 的 pytest 插件。

测试框架要求在导入任何 `akaribot.core.*` 之前，使 `AKARI_CONFIG_PATH`、`AKARI_UNION_MERGE_LOGS_PATH`
与语言快照缓存目录生效（参见 `akaribot/testing/runner.py` 的引导函数）。

`akaribot.core.constants` 在导入阶段即由 `akaribot.core.paths` 固定配置目录与合并日志目录，
`akaribot.core.config` 在导入阶段还会执行配置版本迁移。
由于 `-p` 与 entry-point 插件会先于 `conftest.py` 导入，引导逻辑必须保留在此处而非放入 pytest 插件模块。

用例的收集与执行参见 `akaribot/testing/pytest_plugin.py`，pytest 仅作为该框架的第二个前端。
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# 在导入任何 akaribot.core.* 前初始化测试环境，确保路径常量与配置迁移读取测试目录。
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
    """提供纯 pytest 风格用例的运行器，子测试失败时直接判定为用例失败。"""
    yield PytestTester("pytest")


@pytest.fixture
def fresh_db():
    """在单个测试内重建内存数据库与模块注册表。"""
    run_in_session_loop(prepare_runtime())
