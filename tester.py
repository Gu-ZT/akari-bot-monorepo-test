"""根目录兼容入口，用于将 `python tester.py` 转发至 `akaribot.testing.runner`。

既有 CI 与文档仍以根目录脚本为入口（`.github/workflows/run-builtin-tester.yml`、`CONTRIBUTING.md`），
因此保留该文件。该文件仅将自身所在的仓库根目录明确告知 runner，再转发至同一份实现。
新脚本与独立安装环境应使用 `python -m akaribot.testing`。
"""

import os
import sys
from pathlib import Path

# 该文件位于仓库根目录，仓库根目录由调用方明确传入，runner 不需要再从自身位置反推。
# 变量名必须与 akaribot.testing.runner.REPO_ROOT_ENV 一致，赋值必须早于该模块导入。
os.environ.setdefault("AKARI_REPO_ROOT", str(Path(__file__).resolve().parent))

from akaribot.testing import runner as _runner  # noqa: E402

if __name__ == "__main__":
    sys.exit(_runner.run())

# 使用模块别名而非逐个重新导出，因为 conftest.py 与包内测试会替换 tester 模块的属性。
# 别名可以使对应补丁与 runner 的全局状态指向同一对象。
else:
    sys.modules[__name__] = _runner
