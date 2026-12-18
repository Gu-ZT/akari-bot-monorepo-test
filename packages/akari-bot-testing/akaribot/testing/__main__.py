"""``python -m akaribot.testing`` 的入口。

测试配置的初始化发生在 :mod:`akaribot.testing.runner` 的导入阶段，且必须早于任何
``akaribot.core`` 导入，因此该模块仅转发给轻入口，在并发模式下延迟至各工作进程再导入 core（参见 ``__init__.py``）。
"""

import sys

from .parallel import cli_main

if __name__ == "__main__":
    sys.exit(cli_main())
