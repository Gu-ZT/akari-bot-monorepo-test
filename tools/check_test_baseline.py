"""将失败的用例清单与基准对比，仅允许基准中按名称列出的失败存在。

基准将既有失败记录为一份可提交的清单，便于单独识别新增失败。

测试运行器发现任何失败即以非 0 退出码退出，CI 仅记录退出码。
最终判定由该工具按名称对比得出，仓库内仅提交精简后的基准清单。

新增、消失与错误文本变化均判定为失败，因此 `|| true` 与“失败数量未变化”均无法作为通过依据。
既有失败修复后基准必须同步缩小，否则基准中残留的已修复条目会使该工具判定失败。

CI 将用例拆分为多个分片并行执行，每个分片分别生成一份 JUnit 报告。该工具先合并多份报告再对比，
基准因此始终保持唯一，与分片数量无关。

用法：
    python tools/check_test_baseline.py --junit junit.xml --baseline tools/test_baseline.txt
    python tools/check_test_baseline.py --junit junit-1.xml --junit junit-2.xml --baseline tools/test_baseline.txt
    python tools/check_test_baseline.py --junit junit.xml --baseline tools/test_baseline.txt --update

退出码为 0 表示一致，1 表示清单不一致，2 表示输入不可读。
"""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_JUNIT = PROJECT_ROOT / "junit.xml"
DEFAULT_BASELINE = PROJECT_ROOT / "tools" / "test_baseline.txt"

FAILURE_TAGS = ("failure", "error")
SEPARATOR = "\t"
HEADER = "# 期望失败的测试：<用例名>\\t<failure|error>\\t<消息>，由 tools/check_test_baseline.py --update 生成。"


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
        """基准文件中的一行记录。"""
        return SEPARATOR.join((self.name, self.kind, self.message))


def read_failures(path: Path) -> list[Failure]:
    """从 junit.xml 读取全部失败与错误记录。

    :param path: junit.xml 路径。
    :return: 失败记录列表，按用例名称、类型与消息排序。
    :raises OSError: 文件不可读。
    :raises ET.ParseError: 不是有效的 XML。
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
    :raises ValueError: 某行不满足 3 段格式。
    """
    entries: list[Failure] = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.rstrip("\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split(SEPARATOR)
        if len(parts) != 3:
            raise ValueError(f"{path}:{number} 不是「用例名\\t类型\\t消息」三段制：{line!r}")
        entries.append(Failure(name=parts[0], kind=parts[1], message=parts[2]))
    return sorted(entries, key=lambda item: (item.name, item.kind, item.message))


def compare(baseline: list[Failure], actual: list[Failure]) -> tuple[list[str], list[str], list[str]]:
    """比较基准与实际失败的用例清单。

    结果分为 3 类。基准中有、实际没有的条目应当从基准中删除。实际有、基准没有的条目属于新增失败。
    同名但类型或消息不同的条目属于错误文本变化。

    同名用例仅归入第三类，避免同一条变化被报告 3 次而掩盖真正的“新增”与“消失”。

    :param baseline: 基准记录。
    :param actual: 实际记录。
    :return: 消失、新增与文本变化 3 类记录列表组成的三元组，元素为常规文本行。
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
            changed.append(f"{name}：基线 {before} → 实际 {after}")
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
    parser = argparse.ArgumentParser(description="测试失败清单与基准按名称对比")
    parser.add_argument(
        "--junit",
        metavar="PATH",
        type=Path,
        nargs="+",
        action="extend",
        help="junit.xml 路径，省略时读取 junit.xml，可给出多份并在对比前合并",
    )
    parser.add_argument("--baseline", metavar="PATH", type=Path, default=DEFAULT_BASELINE, help="基线清单路径")
    parser.add_argument("--update", action="store_true", help="用本次实际失败集合重写基线，不判定成败")
    return parser


def main(argv: list[str] | None = None) -> int:
    """主入口函数，返回进程退出码，0 表示失败的用例清单与基准按名称一一对应。"""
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
        print(f"已用 {len(actual)} 条失败记录重写 {args.baseline}。")
        return 0

    try:
        baseline = read_baseline(args.baseline)
    except (OSError, ValueError) as error:
        print(f"无法读取 {args.baseline}：{error}", file=sys.stderr)
        return 2

    vanished, added, changed = compare(baseline, actual)
    print(f"基线 {len(baseline)} 条，实际 {len(actual)} 条（{len(junit_paths)} 份 junit）。")
    if not (vanished or added or changed):
        print("失败集合与基线逐名一致。")
        return 0
    if added:
        print(f"新增失败 {len(added)} 条（基线里没有，必须修掉或说明后更新基线）：")
        for line in added:
            print(f"  + {line}")
    if vanished:
        print(f"基线里有 {len(vanished)} 条本次未失败（修好了就同步缩小基线）：")
        for line in vanished:
            print(f"  - {line}")
    if changed:
        print(f"{len(changed)} 条同名用例的错误文本变化：")
        for line in changed:
            print(f"  ~ {line}")
    print("失败集合与基线不一致，退出码 1。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
