"""core 的命令行入口。

CLI 通过子进程调用该包下的模块执行实例操作。每个模块均可独立通过
``python -m akaribot.core.entrypoints.<模块名称>`` 运行，并自行解析 ``AKARI_INSTANCE_DIR``。
"""
