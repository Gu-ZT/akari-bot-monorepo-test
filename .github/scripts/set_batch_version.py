"""将 workspace 的全部成员包切换至同一批次版本，用于 TestPyPI 重复试运行。

首次发布候选版本使用各成员包 pyproject.toml 中声明的版本。同名文件在 TestPyPI 上不能覆盖，
因此代码改动后重新试运行需要更换批次版本。

该工具将全部 workspace 成员包的 `version` 修改为指定值（例如 `0.1.0.post1`）。
若目标版本仍满足既有内部依赖约束，原依赖声明即可保持不变。

用法：

    python .github/scripts/set_batch_version.py 0.1.0.post1
    python .github/scripts/set_batch_version.py 0.1.0.post1 --dry-run
    git checkout -- packages            # 本机试运行结束后恢复

CI 在临时克隆的仓库中运行，运行结束后自动丢弃工作区。
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
VERSION_LINE = re.compile(r'^version = "[^"]*"$', re.MULTILINE)


def workspace_pyprojects() -> list[Path]:
    """列出 workspace 内全部成员包的 pyproject.toml。

    :return: pyproject.toml 路径列表。
    """
    return sorted((REPO_ROOT / "packages").glob("**/pyproject.toml"))


def set_version(path: Path, version: str, dry_run: bool) -> str:
    """修改单个 pyproject.toml 的 project.version。

    :param path: pyproject.toml 路径。
    :param version: 目标版本。
    :param dry_run: 为 True 时仅校验版本行格式并保持文件原样。
    :return: 原版本。
    """
    text = path.read_text(encoding="utf-8")
    project = tomllib.loads(text).get("project", {})
    current = project.get("version")
    if not current:
        raise SystemExit(f"{path} 缺少 project.version")
    if VERSION_LINE.search(text) is None:
        raise SystemExit(f"不支持 {path} 中的 version 行格式")
    if not dry_run:
        updated = VERSION_LINE.sub(f'version = "{version}"', text, count=1)
        path.write_text(updated, encoding="utf-8")
    return current


def main(argv: list[str] | None = None) -> int:
    """命令行主入口。

    :param argv: 命令行参数，默认读取 `sys.argv[1:]`。
    :return: 进程退出码。
    """
    parser = argparse.ArgumentParser(description="将全部成员包切换至同一批次版本")
    parser.add_argument("version", help="目标版本，例如 0.1.0.post1")
    parser.add_argument("--dry-run", action="store_true", help="仅列出待修改的成员包")
    args = parser.parse_args(argv)

    files = workspace_pyprojects()
    if not files:
        print("packages/ 目录下未找到任何 pyproject.toml", file=sys.stderr)
        return 1
    changed = 0
    for path in files:
        current = set_version(path, args.version, args.dry_run)
        if current != args.version:
            changed += 1
            print(f"{path.relative_to(REPO_ROOT)}: {current} -> {args.version}")
    action = "将修改" if args.dry_run else "已修改"
    print(f"{action} {changed} 个成员包（共 {len(files)} 个）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
