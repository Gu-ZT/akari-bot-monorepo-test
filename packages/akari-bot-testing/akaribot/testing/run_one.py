"""单文件测试运行入口，用于在开发阶段运行单个测试文件或指定测试入口。"""

import asyncio
import importlib.util
import os
import sys
import traceback
from pathlib import Path

# 导入 akaribot.testing.runner 会初始化测试环境（配置目录、合并日志目录、语言快照缓存）。
# 该导入必须早于任何 akaribot.core.* 模块，使单个入口运行与全量运行共用同一隔离规则。
from akaribot.testing.runner import REPO_ROOT, cleanup_test_environment  # noqa: E402

from akaribot.testing.mock.database import close_db, init_db  # noqa: E402
from akaribot.testing.mock.loader import load_modules  # noqa: E402
from akaribot.testing.mock.random import Random  # noqa: E402
from akaribot.testing.process import run_function_entry  # noqa: E402


def _resolve_test_path(raw_path: str) -> Path:
    candidate = Path(raw_path).expanduser()
    if not candidate.is_absolute() and not candidate.exists() and REPO_ROOT is not None:
        repo_candidate = REPO_ROOT / candidate
        if repo_candidate.exists():
            return repo_candidate
    return candidate


async def main(path: str, entry: str) -> int:
    """运行测试文件中的指定入口或全部测试入口，并输出每条用例的结果。

    :param path: 测试文件路径，相对路径在当前目录不存在时按仓库根目录解析。
    :param entry: 入口函数名称，为空时运行该文件中所有以 ``test_`` 开头的函数。
    :return: 进程退出码，全部通过时返回 0，存在失败时返回 1。
    """
    resolved_path = _resolve_test_path(path)
    await init_db()
    await load_modules(show_logs=False, monkey_patches={"Random": Random()})

    spec = importlib.util.spec_from_file_location("one", str(resolved_path))
    if spec is None or spec.loader is None:
        print(f"ERROR: failed to load test file {resolved_path}")
        await close_db()
        return 1
    mod = importlib.util.module_from_spec(spec)
    sys.modules["one"] = mod
    spec.loader.exec_module(mod)

    failed = 0
    entries = [entry] if entry else [n for n in dir(mod) if n.startswith("test_")]
    for name in entries:
        res = await run_function_entry(getattr(mod, name), is_ci=True)
        print(f"=== {name} ===")
        if res.get("timeout"):
            failed += 1
            detail = f"no progress for {res.get('timeout_limit')} seconds"
            if active_test := res.get("active_test"):
                detail += f" while running {active_test!r}"
            print(f"  ERROR: {detail}; completed subtests: {res.get('completed_tests', 0)}")
            continue
        if res.get("skipped"):
            failed += 1
            print("  ERROR: test infrastructure skipped this entry")
            continue
        for r in res.get("results", []):
            status = "PASS" if r.get("match") else "FAIL"
            if not r.get("match"):
                failed += 1
            label = r.get("note") or r.get("input") or r.get("expected") or "?"
            print(f"  [{status}] {label}")
            if not r.get("match"):
                print(f"         action={r.get('action')} detail={r}")
        if res.get("error"):
            failed += 1
            print(f"  ERROR: {res.get('error')}")

    await close_db()
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法：python -m akaribot.testing.run_one <测试文件> [入口函数名]", file=sys.stderr)
        sys.exit(2)
    target_path = sys.argv[1]
    target_entry = sys.argv[2] if len(sys.argv) > 2 else ""
    try:
        code = asyncio.run(main(target_path, target_entry))
    except Exception:
        traceback.print_exc()
        code = 1
    # 框架加载的模块会残留未完成的后台任务，此处强制退出以避免进程在清理阶段阻塞。
    cleanup_test_environment()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
