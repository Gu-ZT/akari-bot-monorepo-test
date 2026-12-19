"""对比实际失败用例与基准清单，仅当两者按名称与错误内容完全一致时通过。

基准文件用于记录当前允许的既有失败条目，便于识别新增失败。

测试运行器遇到任何失败均会返回非 0 退出码。CI 会将 JUnit 报告传入该工具与基准清单逐项对比，最终成败以退出码为准。

新增失败、基准中已修复的残留条目，以及同名用例的失败类型或错误消息变化，均会判定为检查失败。既有失败修复后必须同步从基准清单中移除对应条目。

CI 将用例拆分为多个分片并行执行，每个分片生成 1 份 JUnit 报告。该工具会先合并多份报告再与基准对比，因此整个仓库仅需维护 1 份基准清单，与分片数量无关。

用法：
    python .agents/scripts/check_test_baseline.py --junit junit.xml --baseline .agents/scripts/test_baseline.txt
    python .agents/scripts/check_test_baseline.py --junit junit-1.xml --junit junit-2.xml --baseline .agents/scripts/test_baseline.txt
    python .agents/scripts/check_test_baseline.py --junit junit.xml --baseline .agents/scripts/test_baseline.txt --update

返回退出码 0 表示清单一致或基准更新成功，1 表示清单不一致，2 表示文件不可读、格式无效或写入失败。
"""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_JUNIT = PROJECT_ROOT / "junit.xml"
DEFAULT_BASELINE = PROJECT_ROOT / ".agents" / "scripts" / "test_baseline.txt"

FAILURE_TAGS = ("failure", "error")
SEPARATOR = "\t"
HEADER = "# 预期失败的测试清单，每行格式为 `<用例名称>\\t<failure|error>\\t<消息>`，由 .agents/scripts/check_test_baseline.py --update 生成。"


@dataclass(frozen=True)
class Failure:
    """一条失败记录。

    :param name: JUnit 中的用例名称（包含 `::` 子用例后缀）。
    :param kind: `failure` 或 `error`。
    :param message: JUnit 的 `message` 属性，缺失时为空字符串。
    """

    name: str
    kind: str
    message: str

    def line(self) -> str:
        """返回基准文件中的单行记录。"""
        return SEPARATOR.join((self.name, self.kind, self.message))


def read_failures(path: Path) -> list[Failure]:
    """从 JUnit XML 报告读取全部失败与错误记录。

    :param path: JUnit XML 报告路径。
    :return: 失败记录列表，按用例名称、类型与消息排序。
    :raises OSError: 文件不可读。
    :raises ET.ParseError: 文件内容不是有效的 XML。
    """
    root = ET.parse(path).getroot()
    found: list[Failure] = []
    for case in root.iter("testcase"):
        name = str(case.attrib.get("name") or "")
        for child in case:
            if child.tag not in FAILURE_TAGS:
                continue
            found.append(Failure(name=name, kind=child.tag, message=str(child.attrib.get("message") or "")))
    return sorted(found, key=lambda item: (item.name, item.kind, item.message))


def read_baseline(path: Path) -> list[Failure]:
    """读取基准清单，跳过空行与以 `#` 开头的行。

    :param path: 基准文件路径。
    :return: 基准中的失败记录。
    :raises OSError: 文件不可读。
    :raises ValueError: 文件中存在不符合 3 列制表符分隔格式的行。
    """
    entries: list[Failure] = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.rstrip("\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split(SEPARATOR)
        if len(parts) != 3:
            raise ValueError(f"{path}:{number} 不符合“用例名称\\t类型\\t消息”的 3 列格式：{line!r}")
        entries.append(Failure(name=parts[0], kind=parts[1], message=parts[2]))
    return sorted(entries, key=lambda item: (item.name, item.kind, item.message))


def compare(baseline: list[Failure], actual: list[Failure]) -> tuple[list[str], list[str], list[str]]:
    """比较基准清单与实际失败记录。

    对比结果分为 3 类，依次为仅存在于基准中的已修复条目、仅存在于实际结果中的新增失败，以及同名但失败类型或错误消息有变化的条目。

    同名用例的内容变化仅归入第 3 类，避免同一条变动同时出现在已修复和新增列表中。

    :param baseline: 基准记录。
    :param actual: 实际记录。
    :return: 由已修复、新增失败与内容变化 3 组格式化文本行组成的三元组。
    """
    by_name_baseline: dict[str, list[Failure]] = {}
    by_name_actual: dict[str, list[Failure]] = {}
    for item in baseline:
        by_name_baseline.setdefault(item.name, []).append(item)
    for item in actual:
        by_name_actual.setdefault(item.name, []).append(item)

    shared = set(by_name_baseline) & set(by_name_actual)
    vanished = [
        item.line()
        for name in sorted(set(by_name_baseline) - shared)
        for item in sorted(by_name_baseline[name], key=str)
    ]
    added = [
        item.line() for name in sorted(set(by_name_actual) - shared) for item in sorted(by_name_actual[name], key=str)
    ]
    changed: list[str] = []
    for name in sorted(shared):
        before = sorted((item.kind, item.message) for item in by_name_baseline[name])
        after = sorted((item.kind, item.message) for item in by_name_actual[name])
        if before != after:
            changed.append(f"{name}：基准 {before} → 实际 {after}")
    return vanished, added, changed


def write_baseline(path: Path, failures: list[Failure]) -> None:
    """将失败的用例清单写入基准文件。

    :param path: 基准文件路径。
    :param failures: 要写入的记录。
    """
    lines = [HEADER, *(item.line() for item in failures)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    """配置命令行入口参数。"""
    parser = argparse.ArgumentParser(description="将测试失败用例与基准清单按名称对比")
    parser.add_argument(
        "--junit",
        metavar="PATH",
        type=Path,
        nargs="+",
        action="extend",
        help="JUnit XML 报告路径，省略时默认读取 junit.xml，可多次指定并在对比前合并",
    )
    parser.add_argument("--baseline", metavar="PATH", type=Path, default=DEFAULT_BASELINE, help="基准清单路径")
    parser.add_argument("--update", action="store_true", help="使用本次实际失败记录更新基准文件，跳过对比检查")
    return parser


def main(argv: list[str] | None = None) -> int:
    """命令行主入口。

    :param argv: 命令行参数，省略时读取 `sys.argv[1:]`。
    :return: 进程退出码。0 表示清单一致或基准更新成功，1 表示清单不一致，2 表示文件不可读、格式无效或写入失败。
    """
    args = build_parser().parse_args(argv)
    junit_paths = args.junit or [DEFAULT_JUNIT]
    actual: list[Failure] = []
    for path in junit_paths:
        try:
            actual.extend(read_failures(path))
        except (OSError, ET.ParseError) as error:
            print(f"无法读取 {path}：{error}", file=sys.stderr)
            return 2
    actual.sort(key=lambda item: (item.name, item.kind, item.message))

    if args.update:
        try:
            write_baseline(args.baseline, actual)
        except OSError as error:
            print(f"无法写入 {args.baseline}：{error}", file=sys.stderr)
            return 2
        print(f"已将 {len(actual)} 条失败记录写入 {args.baseline}。")
        return 0

    try:
        baseline = read_baseline(args.baseline)
    except (OSError, ValueError) as error:
        print(f"无法读取 {args.baseline}：{error}", file=sys.stderr)
        return 2

    vanished, added, changed = compare(baseline, actual)
    print(f"基准 {len(baseline)} 条，实际 {len(actual)} 条（共合并 {len(junit_paths)} 份 JUnit 报告）。")
    if not (vanished or added or changed):
        print("实际失败用例与基准清单按名称一一对应。")
        return 0
    if added:
        print(f"新增 {len(added)} 条失败（未在基准中列出，请修复或在说明原因后更新基准）：")
        for line in added:
            print(f"  + {line}")
    if vanished:
        print(f"基准中有 {len(vanished)} 条用例本次未失败（已修复的条目应同步从基准中移除）：")
        for line in vanished:
            print(f"  - {line}")
    if changed:
        print(f"有 {len(changed)} 条同名用例的失败类型或错误消息发生变化：")
        for line in changed:
            print(f"  ~ {line}")
    print("失败用例与基准清单不一致，退出码 1。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
