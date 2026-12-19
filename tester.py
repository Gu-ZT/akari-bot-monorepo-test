"""根目录兼容入口，用于将 `python tester.py` 转发至 `akaribot.testing.runner`。

既有工作流与兼容调用仍以根目录脚本为入口，因此保留该文件。该文件先将所在仓库根目录写入环境变量，再转发至 `akaribot.testing.runner`。

新脚本与独立安装环境应使用 `python -m akaribot.testing`。
"""

import os
import sys
from pathlib import Path

# 在导入 runner 前通过环境变量指定仓库根目录，确保路径直接以该文件所在目录为准。
# 环境变量名必须与 akaribot.testing.runner.REPO_ROOT_ENV 保持一致。
os.environ.setdefault("AKARI_REPO_ROOT", str(Path(__file__).resolve().parent))

from akaribot.testing import runner as _runner  # noqa: E402

if __name__ == "__main__":
    sys.exit(_runner.run())

# 使用模块别名而非逐个重新导出，因为 conftest.py 与包内测试会替换 tester 模块的属性。
# 该别名使 tester 与 runner 指向同一模块对象，确保属性替换直接作用于 runner 的全局状态。
else:
    sys.modules[__name__] = _runner
