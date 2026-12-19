""".github/scripts/test_shard.py 加权最长处理时间优先（LPT）分片单元测试。

验证分片覆盖完整（0 遗漏、0 重复）、静态启发式与历史 JUnit 耗时的均衡度提升，以及 `--shard`、`--total`、`--junit` 命令行接口行为。
"""

import contextlib
import importlib.util
import io
import sys
import tempfile
from pathlib import Path

from akaribot.testing import Tester, func_case

REPO_ROOT = Path(__file__).resolve().parents[3]
TOOL_PATH = REPO_ROOT / ".github" / "scripts" / "test_shard.py"


def _tool():
    spec = importlib.util.spec_from_file_location("test_shard_under_test", TOOL_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _write_case_file(root: Path, relative: str, func_names: list[str], extra_lines: int = 10) -> str:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    body = ["from akaribot.testing import func_case\n"]
    for name in func_names:
        body.append(f"@func_case\nasync def {name}(tester):\n    return tester\n")
    body.extend("# 填充行。\n" for _ in range(extra_lines))
    path.write_text("\n".join(body), encoding="utf-8")
    return relative


def _test_full_repo_shards_cover_all_files_without_duplicates():
    tool = _tool()
    files = tool.collect_test_files()
    shards = tool.assign_shards(files, 8)
    flattened = [path for shard in shards for path in shard]
    return (
        len(shards) == 8
        and all(shards)
        and len(flattened) == len(files)
        and set(flattened) == set(files)
        and all(shard == sorted(shard) for shard in shards)
    )


def _test_collect_skips_helpers_and_private_files():
    tool = _tool()
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        expected = sorted(
            [
                _write_case_file(tmp, "packages/sample/tests/test_ok.py", ["test_ok"]),
                _write_case_file(tmp, ".agents/scripts/tests/test_script.py", ["test_script"]),
                _write_case_file(tmp, ".github/scripts/tests/test_ci.py", ["test_ci"]),
                _write_case_file(tmp, "tools/tests/test_tool.py", ["test_tool"]),
            ]
        )
        _write_case_file(tmp, "packages/sample/tests/helpers/worker.py", ["test_worker"])
        _write_case_file(tmp, "packages/sample/tests/_private.py", ["test_private"])
        _write_case_file(tmp, "packages/sample/tests/.hidden.py", ["test_hidden"])
        collected = tool.collect_test_files(repo_root=tmp)
    return collected == expected


def _test_static_heuristic_weights_and_skew_reduction():
    tool = _tool()
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        # 故意将 4 个重型 TUI 文件排在模 4 同余位置，模拟按序号取模产生的严重倾斜。
        files: list[str] = []
        true_costs: dict[str, float] = {}
        for index in range(16):
            if index % 4 == 0:
                rel = _write_case_file(
                    tmp, f"packages/pkg_{index:02d}/tests/test_tui_panel.py", [f"test_tui_{index}"], 200
                )
                true_costs[rel] = 30.0
            elif index % 4 == 1:
                rel = _write_case_file(
                    tmp, f"packages/pkg_{index:02d}/tests/test_entrypoint_case.py", [f"test_ep_{index}"], 120
                )
                true_costs[rel] = 8.0
            else:
                rel = _write_case_file(tmp, f"packages/pkg_{index:02d}/tests/test_small.py", [f"test_sm_{index}"], 20)
                true_costs[rel] = 0.5
            files.append(rel)

        w_tui = tool.estimate_file_weight(files[0], repo_root=tmp)
        w_heavy = tool.estimate_file_weight(files[1], repo_root=tmp)
        w_small = tool.estimate_file_weight(files[2], repo_root=tmp)

        modulo_shards = [files[i::4] for i in range(4)]
        lpt_shards = tool.assign_shards(files, 4, repo_root=tmp)

        modulo_max = max(sum(true_costs[f] for f in shard) for shard in modulo_shards)
        lpt_max = max(sum(true_costs[f] for f in shard) for shard in lpt_shards)

    return w_tui > w_heavy > w_small and lpt_max < modulo_max and lpt_max <= 40.0


def _test_junit_durations_drive_lpt_and_fallback_for_new_files():
    tool = _tool()
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        f_a = _write_case_file(tmp, "packages/sample/tests/test_alpha.py", ["test_a1", "test_a2"], 10)
        f_b = _write_case_file(tmp, "packages/sample/tests/test_beta.py", ["test_b"], 10)
        f_c = _write_case_file(tmp, "packages/sample/tests/test_gamma.py", ["test_c"], 10)
        f_new = _write_case_file(tmp, "packages/sample/tests/test_tui_new.py", ["test_new"], 100)

        junit = tmp / "junit.xml"
        junit.write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            "<testsuites>\n"
            '  <testsuite name="Function Tests">\n'
            '    <testcase name="test_a1" time="40.0" />\n'
            '    <testcase name="test_a2" time="20.0" />\n'
            '    <testcase name="test_b" time="50.0" />\n'
            '    <testcase name="test_c" time="10.0" />\n'
            "  </testsuite>\n"
            "</testsuites>\n",
            encoding="utf-8",
        )
        broken = tmp / "broken.xml"
        broken.write_text("<not-valid-xml", encoding="utf-8")

        durations = tool.load_junit_durations([junit, tmp / "missing.xml", broken])
        w_a = tool.estimate_file_weight(f_a, repo_root=tmp, durations=durations)
        w_b = tool.estimate_file_weight(f_b, repo_root=tmp, durations=durations)
        w_c = tool.estimate_file_weight(f_c, repo_root=tmp, durations=durations)
        w_new = tool.estimate_file_weight(f_new, repo_root=tmp, durations=durations)

        shards = tool.assign_shards([f_a, f_b, f_c], 2, repo_root=tmp, durations=durations)
        totals = sorted(
            sum(tool.estimate_file_weight(f, repo_root=tmp, durations=durations) for f in s) for s in shards
        )

    return w_a == 60.0 and w_b == 50.0 and w_c == 10.0 and w_new > 15.0 and totals == [60.0, 60.0]


def _test_cli_compatibility_and_bounds():
    tool = _tool()
    all_files = tool.collect_test_files()
    collected: list[str] = []
    for shard_index in range(1, 5):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = tool.main(["--shard", str(shard_index), "--total", "4"])
        if code != 0:
            return False
        collected.extend(line for line in stdout.getvalue().splitlines() if line)

    empty_stderr = io.StringIO()
    with contextlib.redirect_stderr(empty_stderr):
        empty_code = tool.main(["--shard", str(len(all_files) + 1), "--total", str(len(all_files) + 1)])

    invalid_raised = False
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            tool.main(["--shard", "5", "--total", "4"])
        except SystemExit as exc:
            invalid_raised = exc.code == 2

    return len(collected) == len(all_files) and set(collected) == set(all_files) and empty_code == 1 and invalid_raised


@func_case
async def test_shard_distribution(tester: Tester):
    """test_shard 加权分片脚本测试。"""
    for function, label in (
        (_test_full_repo_shards_cover_all_files_without_duplicates, "整个仓库 8 个分片完整覆盖全部文件且无遗漏和重复"),
        (_test_collect_skips_helpers_and_private_files, "收集测试文件时跳过 helpers 目录与下划线或点号开头文件"),
        (_test_static_heuristic_weights_and_skew_reduction, "静态启发式权重分级正确且显著降低分片倾斜"),
        (_test_junit_durations_drive_lpt_and_fallback_for_new_files, "历史 JUnit 耗时驱动 LPT 均衡且新增文件平滑回退"),
        (_test_cli_compatibility_and_bounds, "命令行参数、空分片与越界检查"),
    ):
        await tester.test(function, label)
    return tester
