"""输出指定分片应当执行的测试文件。

CI 将全量用例拆分为多个 job 并行执行。
分片按加权最长耗时优先（LPT）策略分配，优先使用历史 JUnit 报告中的耗时，缺失时按内置启发式权重估算，使各分片耗时均衡。

收集范围与 runner 的 `REPO_TEST_ROOT_PATTERNS` 一致（各成员包与仓库脚本目录的 `tests/`），确保分片完整覆盖默认运行收集的全部测试文件。

用法：
    python .github/scripts/test_shard.py --shard 1 --total 8
    python .github/scripts/test_shard.py --shard 1 --total 8 --junit junit.xml
"""

from __future__ import annotations

import argparse
import ast
import heapq
import sys
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_ROOT_PATTERNS = (
    "packages/*/tests",
    "packages/*/*/tests",
    ".agents/scripts/tests",
    ".github/scripts/tests",
    "tools/tests",
)

# 无历史 JUnit 数据时的静态启发式权重（单位近似为秒），与真实 JUnit 耗时保持同一量纲。
_TUI_BASE_WEIGHT = 15.0
_TUI_LINE_WEIGHT = 0.015
_HEAVY_PREFIXES = ("test_entrypoint_", "test_rpc_", "test_run_")
_HEAVY_BASE_WEIGHT = 4.0
_HEAVY_LINE_WEIGHT = 0.004
_DEFAULT_LINE_WEIGHT = 0.001
_MIN_FILE_WEIGHT = 0.001


def collect_test_files(repo_root: Path = REPO_ROOT) -> list[str]:
    """按仓库相对路径列出全部测试文件，顺序固定。

    跳过以下划线或点开头的文件及 `helpers/` 子目录下的辅助模块，与 `parallel.collect_test_files()` 保持一致。

    :param repo_root: 仓库根目录路径。
    :return: 已排序的测试文件路径列表。
    """
    files: set[Path] = set()
    for pattern in TEST_ROOT_PATTERNS:
        for root in sorted(repo_root.glob(pattern)):
            if not root.is_dir():
                continue
            for path in root.rglob("*.py"):
                if path.name.startswith(("_", ".")):
                    continue
                if "helpers" in path.relative_to(root).parts[:-1]:
                    continue
                files.add(path)
    return [str(path.relative_to(repo_root).as_posix()) for path in sorted(files)]


def _is_func_case_decorator(decorator: ast.expr) -> bool:
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    if isinstance(target, ast.Name):
        return target.id == "func_case"
    if isinstance(target, ast.Attribute):
        return target.attr == "func_case"
    return False


def _extract_func_cases(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return []
    names: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
            _is_func_case_decorator(item) for item in node.decorator_list
        ):
            names.append(node.name)
    return names


def _count_lines(path: Path) -> int:
    try:
        return max(len(path.read_text(encoding="utf-8").splitlines()), 1)
    except (OSError, UnicodeDecodeError):
        return 1


def load_junit_durations(paths: Sequence[Path]) -> dict[str, float]:
    """从 1 份或多份 JUnit XML 报告中提取各用例入口的历史耗时。

    缺失或格式损坏的报告会被跳过，以便首次运行或缓存失效时自动回退至静态权重。

    :param paths: JUnit XML 文件路径列表。
    :return: 用例名称或文件路径到耗时（秒）的映射。
    """
    durations: dict[str, float] = {}
    for path in paths:
        if not path.is_file():
            continue
        try:
            root = ET.parse(path).getroot()
        except (ET.ParseError, OSError):
            continue
        for testcase in root.iter("testcase"):
            raw_time = testcase.attrib.get("time")
            if raw_time is None:
                continue
            try:
                seconds = float(raw_time)
            except ValueError:
                continue
            if seconds < 0:
                continue
            name = testcase.attrib.get("name", "").strip()
            if name:
                durations[name] = durations.get(name, 0.0) + seconds
    return durations


def estimate_file_weight(
    relative_path: str,
    *,
    repo_root: Path = REPO_ROOT,
    durations: Mapping[str, float] | None = None,
) -> float:
    """估算单个测试文件的分片权重。

    提供历史 JUnit 耗时且匹配到该文件中的 `@func_case` 入口时，累加对应入口的耗时作为权重。
    否则按文件名前缀与行数计算静态启发式权重（`test_tui_*` 高于重型集成测试，其余按行数估算）。

    :param relative_path: 相对仓库根目录的测试文件路径。
    :param repo_root: 仓库根目录路径。
    :param durations: 可选的历史用例耗时映射。
    :return: 正数权重值，单位近似为秒。
    """
    full_path = repo_root / relative_path
    if durations:
        if relative_path in durations and durations[relative_path] > 0:
            return max(durations[relative_path], _MIN_FILE_WEIGHT)
        func_names = _extract_func_cases(full_path)
        matched = [durations[name] for name in func_names if name in durations]
        if matched:
            return max(sum(matched), _MIN_FILE_WEIGHT)

    filename = full_path.name
    lines = _count_lines(full_path)
    if filename.startswith("test_tui_"):
        return _TUI_BASE_WEIGHT + lines * _TUI_LINE_WEIGHT
    if filename.startswith(_HEAVY_PREFIXES):
        return _HEAVY_BASE_WEIGHT + lines * _HEAVY_LINE_WEIGHT
    return max(lines * _DEFAULT_LINE_WEIGHT, _MIN_FILE_WEIGHT)


def assign_shards(
    files: Sequence[str],
    total: int,
    *,
    repo_root: Path = REPO_ROOT,
    durations: Mapping[str, float] | None = None,
) -> list[list[str]]:
    """按加权最长耗时优先（LPT）策略将测试文件分配至指定数量的分片。

    所有文件按估算权重降序排列（同权重按路径字典序），依次放入当前总权重最小的分片。
    每个分片内部按路径排序，确保输出结果完全确定。

    :param files: 待分配的测试文件路径列表。
    :param total: 分片总数，必须为正整数。
    :param repo_root: 仓库根目录路径。
    :param durations: 可选的历史用例耗时映射。
    :return: 长度为 `total` 的分片列表，每项为已排序的文件路径列表。
    """
    if total < 1:
        raise ValueError(f"分片总数必须大于等于 1：{total}")

    weights = {
        relative_path: estimate_file_weight(relative_path, repo_root=repo_root, durations=durations)
        for relative_path in files
    }
    ranked = sorted(files, key=lambda path: (-weights[path], path))
    heap: list[tuple[float, int, list[str]]] = [(0.0, index, []) for index in range(total)]
    heapq.heapify(heap)

    for path in ranked:
        load, index, bucket = heapq.heappop(heap)
        bucket.append(path)
        heapq.heappush(heap, (load + weights[path], index, bucket))

    by_index = {index: sorted(bucket) for _, index, bucket in heap}
    return [by_index[index] for index in range(total)]


def main(argv: Sequence[str] | None = None) -> int:
    """输出当前分片的文件路径，空分片返回非 0 退出码使调用方明确失败。

    :param argv: 可选的命令行参数列表，省略时读取进程参数。
    :return: 进程退出码。
    """
    parser = argparse.ArgumentParser(description="输出指定分片应当执行的测试文件")
    parser.add_argument("--shard", type=int, required=True, help="分片序号，从 1 开始")
    parser.add_argument("--total", type=int, required=True, help="分片总数")
    parser.add_argument(
        "--junit",
        type=Path,
        action="append",
        default=[],
        help="可选的历史 JUnit XML 报告路径，可多次指定用于按耗时加权分片",
    )
    args = parser.parse_args(argv)
    if args.total < 1 or not 1 <= args.shard <= args.total:
        parser.error(f"分片序号超出范围：{args.shard}/{args.total}")

    durations = load_junit_durations(args.junit)
    shards = assign_shards(collect_test_files(), args.total, durations=durations)
    selected = shards[args.shard - 1]
    if not selected:
        print("该分片未选中任何测试文件，分片数多于文件数。", file=sys.stderr)
        return 1
    for path in selected:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
