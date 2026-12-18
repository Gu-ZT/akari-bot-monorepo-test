"""根目录兼容入口，用于将 `bot` 转发至 `akaribot.core.entrypoints.run`。

机器人入口位于 core 包内，该文件仅保留 2 个兼容用法。

- `import bot`：将 `sys.modules["bot"]` 替换为 run 模块本身，使原有模块的全部名称（包含私有名称）
  原样可见。此处不逐个重新导出，因为 `packages/akari-bot-core/tests/test_jobqueue_daemon.py` 与
  `tests/unit/test_multi_instance.py` 会向 `daemon.server_stop_event` 等模块级变量赋值后再调用
  `daemon.cleanup_processes()`。仅当两者为同一模块对象时，这类赋值才能被函数读取。
- `python bot.py`：转发至 run 模块的 `main()`，由其获取实例级锁并启动守护循环。

新代码应使用 `python -m akaribot.core.entrypoints.run`。
"""

import sys

from akaribot.core.entrypoints import run as _run

# 集中核对既有用例通过 import bot as daemon 访问的兼容接口，缺失时在导入阶段抛出异常，
# 避免用例执行到后续步骤才触发 AttributeError。
_COMPAT_NAMES = (
    "CONFIG_READONLY_ENV",
    "Logger",
    "AdapterInstance",
    "_is_daemon_log",
    "bootstrap_readonly_child",
    "check_instance_conflicts",
    "cleanup_processes",
    "disabled_bots",
    "discover_adapter_instances",
    "go",
    "jobqueue_hub_go",
    "jobqueue_hub_stop_event",
    "main",
    "multiprocessing",
    "pre_init",
    "processes",
    "run_bot",
    "server_go",
    "server_stop_event",
    "terminate_process",
    "warn_if_database_jobqueue_uses_sqlite",
)

_missing_compat_names = [name for name in _COMPAT_NAMES if not hasattr(_run, name)]
if _missing_compat_names:
    raise ImportError(f"akaribot.core.entrypoints.run 缺少兼容名：{_missing_compat_names}")

if __name__ == "__main__":
    _run.main()
else:
    sys.modules[__name__] = _run
