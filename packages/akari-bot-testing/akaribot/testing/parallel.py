"""自研测试框架的多进程并发调度与工作进程入口。

该模块仅依赖标准库，因此主进程在启动并发调度前可以完成参数解析、测试文件收集与 AST 扫描，
将 core 导入与环境初始化推迟至各自隔离的工作进程中执行。
"""

from __future__ import annotations

import argparse
import ast
import glob
import json
import os
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET  # skipcq
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# 环境变量名称与 core.paths、runner、CLI 保持一致，主进程在导入 core 前据此建立隔离。
REPO_ROOT_ENV = "AKARI_REPO_ROOT"
TESTS_PATH_ENV = "AKARI_TESTS_PATH"
TEST_FILTER_ENV = "AKARI_TEST_FILTER"
INSTANCE_DIR_ENV = "AKARI_INSTANCE_DIR"
CLI_HOME_ENV = "AKARIBOT_HOME"
CLI_CACHE_DIR_ENV = "AKARIBOT_CACHE_DIR"
CONFIG_PATH_ENV = "AKARI_CONFIG_PATH"
UNION_MERGE_LOGS_PATH_ENV = "AKARI_UNION_MERGE_LOGS_PATH"
I18N_CACHE_DIR_ENV = "AKARI_BOT_I18N_CACHE_DIR"
MPL_CONFIG_DIR_ENV = "MPLCONFIGDIR"
COVERAGE_FILE_ENV = "COVERAGE_FILE"
JUNIT_PATH_ENV = "AKARI_TEST_JUNIT_PATH"

# 工作进程退出时最长等待 10 秒，超时后强制终止整个进程组。
_WORKER_SHUTDOWN_TIMEOUT = 10.0
# 无历史 junit.xml 时，按启发式权重优先调度耗时较长的 TUI 与子进程测试。
_SLOW_PREFIX_WEIGHTS: tuple[tuple[str, float], ...] = (
    ("test_tui_", 25.0),
    ("test_run_lifecycle", 15.0),
    ("test_entrypoint_", 10.0),
    ("test_rpc_", 10.0),
    ("test_peer_signals", 10.0),
    ("test_config_types", 10.0),
    ("test_docs_", 8.0),
    ("test_runner_options", 8.0),
)


@dataclass(frozen=True)
class RunOptions:
    """本次运行的选项。

    :param paths: 仅运行指定的测试文件或目录，空元组表示按默认范围收集。
    :param cases: 仅运行名称包含指定子串的 ``@func_case``，空元组表示运行全部用例。
    :param ci: 是否按 CI 模式运行，启用时跳过无 Expectation 的用例。
    :param coverage: 是否启用覆盖率收集。
    :param workers: 并发工作进程数配置，可为正整数、``"auto"`` 或 ``None``（使用默认策略）。
    """

    paths: tuple[str, ...] = ()
    cases: tuple[str, ...] = ()
    ci: bool = False
    coverage: bool = False
    workers: int | str | None = None


@dataclass(frozen=True)
class TaskSpec:
    """单个可调度的测试入口任务。

    :param order: 从 1 开始递增的原始发现序号，用于保证 JUnit 输出顺序确定。
    :param path: 测试文件绝对路径。
    :param func_name: 目标 ``@func_case`` 函数名称，为 ``None`` 时由工作进程导入整个文件并收集入口。
    :param weight: LPT 调度估算耗时（秒）。
    """

    order: int
    path: str
    func_name: str | None
    weight: float


def parse_workers(raw: str) -> int | str:
    """解析 ``-j / --workers`` 参数值。

    :param raw: 命令行传入的原始字符串。
    :return: 正整数或 ``"auto"``。
    :raises argparse.ArgumentTypeError: 参数无效，取值必须为 ``auto`` 或正整数。
    """
    value = raw.strip().lower()
    if value == "auto":
        return "auto"
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"workers 必须为正整数或 auto：{raw!r}") from exc
    if parsed < 1:
        raise argparse.ArgumentTypeError(f"workers 必须大于等于 1：{raw!r}")
    return parsed


def parse_options(argv: Sequence[str] | None = None) -> RunOptions:
    """解析测试运行器命令行选项。

    ``--ci`` 与 ``--coverage`` 必须在导入阶段识别，因为 ``IS_CI`` 与 ``ENABLE_COVERAGE``
    在模块导入时读取环境变量，延后至 ``main()`` 解析无法生效。

    :param argv: 参数列表，默认读取 ``sys.argv[1:]``。
    :return: 解析结果。
    :raises SystemExit: ``--help`` 或参数无效。
    """
    parser = argparse.ArgumentParser(
        prog="python -m akaribot.testing",
        description="运行 AkariBot 自研测试框架的全部或部分用例。",
    )
    parser.add_argument("paths", nargs="*", help="仅运行指定的测试文件或目录，省略时按默认范围收集")
    parser.add_argument(
        "--case", action="append", default=[], metavar="NAME", help="仅运行名称包含该子串的用例，可多次指定"
    )
    parser.add_argument("--ci", action="store_true", help="按 CI 模式运行，跳过需要人工复核的用例")
    parser.add_argument("--coverage", action="store_true", help="启用覆盖率收集")
    parser.add_argument(
        "-j",
        "--workers",
        type=parse_workers,
        default=None,
        metavar="N|auto",
        help="并发工作进程数，传入正整数或 auto，默认在 CI 或非交互环境自动启用多进程",
    )
    args = parser.parse_args(argv)
    return RunOptions(
        paths=tuple(args.paths),
        cases=tuple(args.case),
        ci=bool(args.ci),
        coverage=bool(args.coverage),
        workers=args.workers,
    )


def prescan_mode_flags(argv: Sequence[str]) -> tuple[bool, bool]:
    """在导入阶段预扫描 ``--ci`` 与 ``--coverage`` 开关，忽略其余参数。

    :param argv: 命令行参数列表。
    :return: ``(ci, coverage)`` 二元组。
    """
    return "--ci" in argv, "--coverage" in argv


def resolve_worker_count(
    workers: int | str | None,
    task_count: int,
    *,
    is_ci: bool,
    is_tty: bool,
    cpu_count: int | None = None,
) -> int:
    """根据选项、任务数量与运行环境计算实际并发工作进程数。

    :param workers: ``RunOptions.workers`` 取值。
    :param task_count: 待执行任务总数。
    :param is_ci: 是否处于 CI 模式。
    :param is_tty: 标准输入是否为交互终端。
    :param cpu_count: 可选 CPU 核数覆盖值，默认读取 ``os.cpu_count()``。
    :return: 实际使用的工作进程数（至少为 1）。
    """
    if task_count <= 1:
        return 1
    cpus = max(1, cpu_count if cpu_count is not None else (os.cpu_count() or 1))
    if workers is None:
        if is_ci or not is_tty:
            return min(cpus, task_count)
        return 1
    if workers == "auto":
        return min(cpus, task_count)
    return 1 if workers <= 1 else min(workers, task_count)


def resolve_repo_root() -> Path | None:
    """直接解析源码仓库根目录，无需导入 core。

    :return: 仓库根目录路径，非源码仓库运行时返回 ``None``。
    """
    explicit = os.environ.get(REPO_ROOT_ENV)
    if explicit:
        return Path(explicit).expanduser().resolve()
    tests_env = os.environ.get(TESTS_PATH_ENV)
    if tests_env:
        candidate = Path(tests_env).expanduser().resolve().parent
        if (candidate / "packages").is_dir():
            return candidate
    current = Path(__file__).resolve()
    for candidate in current.parents:
        if (candidate / "packages").is_dir() and (candidate / "pyproject.toml").is_file():
            return candidate
    return None


def resolve_tests_path(repo_root: Path | None) -> Path:
    """解析共享测试目录路径，逻辑与 ``core.paths.Paths.tests`` 一致。

    :param repo_root: 源码仓库根目录。
    :return: ``tests`` 目录路径。
    """
    explicit = os.environ.get(TESTS_PATH_ENV)
    if explicit:
        return Path(explicit).expanduser().resolve()
    if repo_root is not None:
        return repo_root / "tests"
    return Path(".").resolve() / "tests"


def source_import_roots(repo_root: Path | None) -> list[Path]:
    """收集源码仓库内各成员包的导入根目录，逻辑与 ``runner._source_import_roots`` 一致。

    :param repo_root: 源码仓库根目录。
    :return: 存在的导入根目录列表。
    """
    if repo_root is None:
        return []
    candidates = [
        repo_root,
        *sorted(path for path in repo_root.glob("packages/*") if (path / "akaribot").is_dir()),
        *sorted(path for path in repo_root.glob("packages/*/*") if (path / "akaribot").is_dir()),
        *sorted(path / "src" for path in repo_root.glob("packages/*") if (path / "src" / "akaribot").is_dir()),
        *sorted(path / "src" for path in repo_root.glob("packages/*/*") if (path / "src" / "akaribot").is_dir()),
    ]
    return [path for path in candidates if path.is_dir()]


def collect_test_files(
    paths: Sequence[str],
    repo_root: Path | None,
    tests_path: Path,
    test_filter: str = "",
) -> list[str]:
    """按运行器约定收集待执行的 Python 测试文件路径。

    :param paths: 命令行明确指定的文件或目录列表，为空时按默认范围收集。
    :param repo_root: 源码仓库根目录。
    :param tests_path: 仓库 ``tests/`` 目录路径。
    :param test_filter: ``AKARI_TEST_FILTER`` 子串筛选条件。
    :return: 排序去重后的文件路径列表。
    """
    if paths:
        selected: list[str] = []
        for raw in paths:
            candidate = Path(raw).expanduser()
            if not candidate.is_absolute() and repo_root is not None:
                candidate = repo_root / candidate
            if candidate.is_dir():
                selected.extend(glob.glob(os.path.join(candidate, "**", "*.py"), recursive=True))
            elif candidate.is_file():
                selected.append(str(candidate))
        return sorted({str(Path(path).resolve()) for path in selected})

    integration_dir = tests_path / "integration"
    integration_files = [
        path
        for path in sorted(glob.glob(str(integration_dir / "**" / "*.py"), recursive=True))
        if not os.path.basename(path).startswith(("_", "."))
    ]
    selector = test_filter.strip().replace("\\", "/")
    if selector:
        integration_files = [path for path in integration_files if selector in path.replace("\\", "/")]

    roots: list[Path] = [tests_path]
    if repo_root is not None:
        for pattern in ("packages/*/tests", "packages/*/*/tests"):
            roots.extend(root for root in sorted(repo_root.glob(pattern)) if root.is_dir())

    files: list[str] = list(integration_files)
    for root in (item for item in roots if item.is_dir()):
        files.extend(
            path
            for path in glob.glob(os.path.join(root, "**", "*.py"), recursive=True)
            if integration_dir not in Path(path).parents
        )
    return sorted({str(Path(path).resolve()) for path in files})


def _is_func_case_decorator(node: ast.expr) -> bool:
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Name):
        return target.id == "func_case"
    if isinstance(target, ast.Attribute):
        return target.attr == "func_case"
    return False


def _has_dynamic_func_case_call(tree: ast.Module) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _is_func_case_decorator(node):
            return True
    return False


def load_junit_durations(junit_path: Path | None) -> dict[str, float]:
    """从已有 ``junit.xml`` 读取历史用例耗时，用于 LPT 排序。

    :param junit_path: ``junit.xml`` 路径。
    :return: 用例名称到耗时（秒）的映射，文件不存在或格式异常时返回空字典。
    """
    if junit_path is None or not junit_path.is_file():
        return {}
    try:
        root = ET.parse(junit_path).getroot()
    except Exception:
        return {}
    durations: dict[str, float] = {}
    for tc in root.iter("testcase"):
        name = tc.attrib.get("name", "")
        if not name or "::" in name:
            continue
        try:
            elapsed = float(tc.attrib.get("time", "0"))
        except ValueError:
            continue
        # 同名用例保留较大耗时值，避免低估耗时而拖慢整体完成时间。
        durations[name] = max(elapsed, durations.get(name, 0.0))
    return durations


def estimate_task_weight(path: str, func_name: str | None, line_count: int, history: Mapping[str, float]) -> float:
    """估算单个任务的 LPT 权重，优先采用历史耗时，缺失时回退至启发式权重。

    :param path: 测试文件路径。
    :param func_name: 入口函数名称。
    :param line_count: 文件行数。
    :param history: 历史耗时映射。
    :return: 估算耗时（秒）。
    """
    if func_name and func_name in history:
        return history[func_name]
    basename = os.path.basename(path)
    for prefix, base_weight in _SLOW_PREFIX_WEIGHTS:
        if basename.startswith(prefix):
            return base_weight + line_count / 200.0
    return max(0.05, line_count / 500.0)


def discover_tasks(
    pyfiles: Sequence[str],
    cases: Sequence[str] = (),
    junit_path: Path | None = None,
) -> list[TaskSpec]:
    """通过静态 AST 扫描发现全部 ``@func_case`` 入口并赋予 LPT 估算权重。

    遇到语法错误或动态注册文件时保留文件级任务，交由工作进程在导入阶段生成一致的错误报告。

    :param pyfiles: 已排序的测试文件路径列表。
    :param cases: ``--case`` 子串筛选条件。
    :param junit_path: 可选的历史 ``junit.xml`` 路径。
    :return: 按原始收集顺序排列的任务列表。
    """
    history = load_junit_durations(junit_path)
    tasks: list[TaskSpec] = []
    order = 0
    for path in pyfiles:
        try:
            source = Path(path).read_text(encoding="utf-8")
        except OSError:
            order += 1
            tasks.append(TaskSpec(order=order, path=path, func_name=None, weight=1.0))
            continue
        line_count = source.count("\n") + 1
        try:
            tree = ast.parse(source, filename=path)
        except SyntaxError:
            order += 1
            tasks.append(TaskSpec(order=order, path=path, func_name=None, weight=1.0))
            continue

        found: list[str] = []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
                _is_func_case_decorator(dec) for dec in node.decorator_list
            ):
                found.append(node.name)

        if found:
            # inspect.getmembers 按成员名称的字典序返回，此处保持相同顺序。
            for name in sorted(found):
                if cases and not any(needle in name for needle in cases):
                    continue
                order += 1
                weight = estimate_task_weight(path, name, line_count, history)
                tasks.append(TaskSpec(order=order, path=path, func_name=name, weight=weight))
        elif _has_dynamic_func_case_call(tree):
            order += 1
            weight = estimate_task_weight(path, None, line_count, history)
            tasks.append(TaskSpec(order=order, path=path, func_name=None, weight=weight))
    return tasks


def schedule_lpt(tasks: Sequence[TaskSpec]) -> list[TaskSpec]:
    """按最长耗时优先（LPT）策略排序任务，权重相同时按原始发现顺序排列。

    :param tasks: 待调度的任务列表。
    :return: 排序后的任务列表。
    """
    return sorted(tasks, key=lambda item: (-item.weight, item.order))


def build_worker_env(
    worker_id: int,
    worker_dir: Path,
    *,
    base_env: Mapping[str, str],
    repo_root: Path | None,
    tests_path: Path,
    is_ci: bool,
    coverage_file: Path | None = None,
    pythonpath: str | None = None,
) -> dict[str, str]:
    """构造单个工作进程的独立隔离环境变量并创建对应临时目录。

    隔离全部 8 项易冲突的状态目录与覆盖率文件，并将源码仓库根目录和测试目录固定指向真实仓库。

    :param worker_id: 工作进程编号。
    :param worker_dir: 该工作进程专属临时根目录。
    :param base_env: 父进程基础环境变量。
    :param repo_root: 源码仓库根目录。
    :param tests_path: 仓库共享 ``tests/`` 目录。
    :param is_ci: 是否启用 CI 模式。
    :param coverage_file: 启用覆盖率时的独立数据文件路径。
    :param pythonpath: 可选 ``PYTHONPATH`` 默认取值。
    :return: 隔离后的环境变量字典。
    """
    del worker_id
    subdirs = {
        INSTANCE_DIR_ENV: worker_dir / "instance",
        CLI_HOME_ENV: worker_dir / "akaribot_home",
        CLI_CACHE_DIR_ENV: worker_dir / "akaribot_cache",
        CONFIG_PATH_ENV: worker_dir / "config",
        UNION_MERGE_LOGS_PATH_ENV: worker_dir / "union_merge_logs",
        I18N_CACHE_DIR_ENV: worker_dir / "i18n_cache",
        MPL_CONFIG_DIR_ENV: worker_dir / "mplconfig",
    }
    for subdir in subdirs.values():
        subdir.mkdir(parents=True, exist_ok=True)

    env = dict(base_env)
    for key, subdir in subdirs.items():
        env[key] = str(subdir)

    if repo_root is not None:
        env[REPO_ROOT_ENV] = str(repo_root)
    env[TESTS_PATH_ENV] = str(tests_path)
    env["PYTHONIOENCODING"] = "UTF-8"
    if is_ci:
        env["CI"] = "1"

    if coverage_file is not None:
        coverage_file.parent.mkdir(parents=True, exist_ok=True)
        env["COVERAGE"] = "1"
        env[COVERAGE_FILE_ENV] = str(coverage_file)
    else:
        env.pop("COVERAGE", None)
        env.pop(COVERAGE_FILE_ENV, None)

    if pythonpath and not env.get("PYTHONPATH"):
        env["PYTHONPATH"] = pythonpath
    return env


def _terminate_process_group(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    if os.name == "posix":
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        try:
            proc.wait(timeout=3.0)
            return
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    else:
        proc.terminate()
        try:
            proc.wait(timeout=3.0)
            return
        except subprocess.TimeoutExpired:
            proc.kill()
    try:
        proc.wait(timeout=2.0)
    except subprocess.TimeoutExpired:
        pass


def _read_log_tail(log_path: str | None, max_chars: int = 4000) -> str:
    if not log_path:
        return ""
    try:
        text = Path(log_path).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""
    if len(text) <= max_chars:
        return text
    return "...(earlier output truncated)\n" + text[-max_chars:]


def _build_junit_xml(
    registry_records: Sequence[dict[str, Any]],
    func_records: Sequence[dict[str, Any]],
    output_path: Path,
) -> None:
    from akaribot.testing.junit import JUnitReport, JUnitTestCase, JUnitTestSuite

    report = JUnitReport()
    registry_suite = JUnitTestSuite("Registry Tests")
    for idx, rec in enumerate(registry_records, 1):
        tc = JUnitTestCase(
            name=str(rec["name"]),
            classname=str(rec.get("classname") or f"RegistryTest.{idx}"),
            time=float(rec.get("time", 0.0)),
        )
        _apply_outcome_to_testcase(tc, rec)
        registry_suite.add_testcase(tc)
    report.add_testsuite(registry_suite)

    func_suite = JUnitTestSuite("Function Tests")
    test_number = len(registry_records)
    for rec in func_records:
        if rec.get("collection_error"):
            tc = JUnitTestCase(
                name=str(rec["name"]),
                classname=str(rec.get("classname") or "TestCollection"),
                time=float(rec.get("time", 0.0)),
            )
            _apply_outcome_to_testcase(tc, rec)
            func_suite.add_testcase(tc)
            continue
        test_number += 1
        tc = JUnitTestCase(
            name=str(rec["name"]),
            classname=f"FunctionTest.{test_number}",
            time=float(rec.get("time", 0.0)),
        )
        _apply_outcome_to_testcase(tc, rec)
        func_suite.add_testcase(tc)
        for sub_idx, sub in enumerate(rec.get("subtests") or (), 1):
            sub_tc = JUnitTestCase(
                name=str(sub["name"]),
                classname=f"FunctionTest.{test_number}.{sub_idx}",
                time=float(sub.get("time", rec.get("time", 0.0))),
            )
            _apply_outcome_to_testcase(sub_tc, sub)
            func_suite.add_testcase(sub_tc)

    if func_suite.test_cases:
        report.add_testsuite(func_suite)
    report.write_to_file(output_path)


def _apply_outcome_to_testcase(tc: Any, rec: Mapping[str, Any]) -> None:
    if rec.get("error"):
        msg, detail = rec["error"]
        tc.error = (str(msg), str(detail))
    elif rec.get("failure"):
        msg, detail = rec["failure"]
        tc.failure = (str(msg), str(detail))
    elif rec.get("skipped") is not None:
        tc.skipped = str(rec["skipped"])


def _combine_coverage(coverage_dir: Path, output_root: Path, *, is_ci: bool) -> None:
    data_files = sorted(str(path) for path in coverage_dir.glob(".coverage.*") if path.is_file())
    if not data_files:
        return
    try:
        import coverage
    except ImportError:
        print("WARNING: coverage package not installed; skipping merged coverage report.", file=sys.stderr)
        return
    try:
        cov = coverage.Coverage(
            data_file=str(output_root / ".coverage"),
            source=["akaribot"],
            omit=[
                "*/tests/*",
                "*/test_*",
                "*/__pycache__/*",
                "*/.venv/*",
            ],
        )
        cov.combine(data_paths=data_files, strict=False, keep=False)
        cov.save()
        print("=" * 60)
        print("Coverage Report:")
        cov.report(show_missing=True)
        html_dir = output_root / "htmlcov"
        cov.html_report(directory=str(html_dir))
        print(f"HTML coverage report generated: {html_dir}/index.html")
        if is_ci:
            coverage_xml = output_root / "coverage.xml"
            cov.xml_report(outfile=str(coverage_xml))
            print(f"XML coverage report generated: {coverage_xml}")
    except Exception as exc:
        print(f"ERROR: Failed to generate merged coverage report: {exc}", file=sys.stderr)


def run_parallel(
    options: RunOptions,
    tasks: Sequence[TaskSpec],
    worker_count: int,
    *,
    repo_root: Path | None,
    tests_path: Path,
    is_ci: bool,
    run_registry: bool = True,
) -> int:
    """启动常驻工作进程池，按 LPT 动态队列并发执行测试并合并报告。

    :param options: 解析后的运行选项。
    :param tasks: 待执行的测试任务列表。
    :param worker_count: 工作进程数量（至少为 2）。
    :param repo_root: 源码仓库根目录。
    :param tests_path: 共享 ``tests/`` 目录路径。
    :param is_ci: 是否处于 CI 模式。
    :param run_registry: 是否由 0 号工作进程检查并执行注册表用例。
    :return: 进程退出码。
    """
    output_root = repo_root if repo_root is not None else Path.cwd()
    roots = source_import_roots(repo_root)
    pythonpath = os.pathsep.join(str(path) for path in roots) if roots else None
    scheduled = schedule_lpt(tasks)
    task_queue: queue.Queue[TaskSpec] = queue.Queue()
    for task in scheduled:
        task_queue.put(task)

    pool_tmp = Path(tempfile.mkdtemp(prefix="akari_test_pool_"))
    coverage_dir = pool_tmp / "coverage"
    log_dir = pool_tmp / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    lock = threading.Lock()
    cancel_event = threading.Event()
    active_procs: dict[int, subprocess.Popen[str]] = {}
    registry_records: list[dict[str, Any]] = []
    func_results_by_order: dict[int, list[dict[str, Any]]] = {}
    completed_tasks = 0
    total_tasks = len(scheduled)
    wall_started = time.perf_counter()

    def _spawn_worker(wid: int, gen: int) -> tuple[subprocess.Popen[str], Path]:
        wdir = pool_tmp / f"worker_{wid}_g{gen}"
        cov_file = coverage_dir / f".coverage.{wid}_{gen}" if options.coverage else None
        env = build_worker_env(
            wid,
            wdir,
            base_env=os.environ,
            repo_root=repo_root,
            tests_path=tests_path,
            is_ci=is_ci,
            coverage_file=cov_file,
            pythonpath=pythonpath,
        )
        popen_kwargs: dict[str, Any] = {
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.DEVNULL,
            "text": True,
            "encoding": "utf-8",
            "bufsize": 1,
            "env": env,
        }
        if os.name == "posix":
            popen_kwargs["start_new_session"] = True
        else:
            popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        proc = subprocess.Popen(
            [sys.executable, "-m", "akaribot.testing.parallel", "--worker"],
            **popen_kwargs,
        )
        with lock:
            active_procs[wid] = proc
        return proc, wdir

    def _kill_all_workers() -> None:
        with lock:
            procs = list(active_procs.values())
        for proc in procs:
            _terminate_process_group(proc)

    def _handle_signal(signum: int, _frame: Any) -> None:
        del signum
        cancel_event.set()
        _kill_all_workers()

    prev_sigint = signal.getsignal(signal.SIGINT)
    prev_sigterm = signal.getsignal(signal.SIGTERM)
    in_main_thread = threading.current_thread() is threading.main_thread()
    if in_main_thread:
        signal.signal(signal.SIGINT, _handle_signal)
        if hasattr(signal, "SIGTERM"):
            signal.signal(signal.SIGTERM, _handle_signal)

    def _record_and_print(wid: int, task: TaskSpec, records: list[dict[str, Any]], log_path: str | None) -> None:
        nonlocal completed_tasks
        with lock:
            func_results_by_order[task.order] = records
            completed_tasks += 1
            done_now = completed_tasks
            for rec in records:
                status = str(rec.get("status", "PASS"))
                elapsed = float(rec.get("time", 0.0))
                name = str(rec.get("name") or task.func_name or Path(task.path).name)
                print(f"[W{wid} {done_now}/{total_tasks} {elapsed:.2f}s {status}] {name}", flush=True)
                if status in {"FAIL", "ERROR", "TIMEOUT"}:
                    detail = rec.get("failure") or rec.get("error")
                    if detail:
                        print(f"  {detail[0]}: {detail[1]}", flush=True)
                    tail = _read_log_tail(log_path, max_chars=2500)
                    if tail:
                        print(tail, flush=True)

    def _wait_ready(proc: subprocess.Popen[str]) -> bool:
        assert proc.stdout is not None
        line = proc.stdout.readline()
        if not line:
            return False
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            return False
        return msg.get("event") == "ready"

    def _shutdown_worker(wid: int, proc: subprocess.Popen[str]) -> None:
        try:
            if proc.poll() is None and proc.stdin is not None:
                proc.stdin.write(json.dumps({"op": "shutdown"}) + "\n")
                proc.stdin.flush()
                proc.wait(timeout=_WORKER_SHUTDOWN_TIMEOUT)
        except Exception:
            _terminate_process_group(proc)
        finally:
            for stream in (proc.stdin, proc.stdout):
                if stream is not None:
                    try:
                        stream.close()
                    except OSError:
                        pass
            with lock:
                if active_procs.get(wid) is proc:
                    active_procs.pop(wid, None)

    def _worker_thread(wid: int) -> None:
        gen = 0
        proc: subprocess.Popen[str] | None = None
        wdir: Path | None = None
        ran_registry = False

        def _ensure_alive() -> bool:
            nonlocal gen, proc, wdir
            if proc is not None and proc.poll() is None:
                return True
            if proc is not None:
                _shutdown_worker(wid, proc)
                proc = None
            gen += 1
            proc, wdir = _spawn_worker(wid, gen)
            if not _wait_ready(proc):
                _terminate_process_group(proc)
                return False
            return True

        try:
            while not cancel_event.is_set():
                if wid == 0 and run_registry and not ran_registry:
                    ran_registry = True
                    if _ensure_alive():
                        assert proc is not None and proc.stdin is not None and proc.stdout is not None
                        reg_log = str(log_dir / "registry.log")
                        proc.stdin.write(json.dumps({"op": "run_registry", "is_ci": is_ci, "log_path": reg_log}) + "\n")
                        proc.stdin.flush()
                        reply_line = proc.stdout.readline()
                        if reply_line:
                            reply = json.loads(reply_line)
                            with lock:
                                registry_records.extend(reply.get("records") or [])
                            if reply.get("cleanup_pending"):
                                _terminate_process_group(proc)
                                proc = None

                try:
                    task = task_queue.get_nowait()
                except queue.Empty:
                    break

                if cancel_event.is_set():
                    break

                if not _ensure_alive():
                    boot_log = str(wdir / "bootstrap.log") if wdir is not None else None
                    err_detail = _read_log_tail(boot_log, max_chars=2000) or "Worker failed to start."
                    _record_and_print(
                        wid,
                        task,
                        [
                            {
                                "name": task.func_name or Path(task.path).name,
                                "status": "ERROR",
                                "time": 0.0,
                                "error": ("Worker startup failed", err_detail),
                            }
                        ],
                        boot_log,
                    )
                    break

                assert proc is not None and proc.stdin is not None and proc.stdout is not None
                task_log = str(log_dir / f"task_{task.order}.log")
                payload = {
                    "op": "run_func",
                    "order": task.order,
                    "path": task.path,
                    "func": task.func_name,
                    "cases": list(options.cases),
                    "is_ci": is_ci,
                    "log_path": task_log,
                }
                try:
                    proc.stdin.write(json.dumps(payload) + "\n")
                    proc.stdin.flush()
                    reply_line = proc.stdout.readline()
                except OSError:
                    reply_line = ""

                if not reply_line:
                    code = proc.poll()
                    _terminate_process_group(proc)
                    proc = None
                    if cancel_event.is_set():
                        break
                    tail = _read_log_tail(task_log, max_chars=2500)
                    _record_and_print(
                        wid,
                        task,
                        [
                            {
                                "name": task.func_name or Path(task.path).name,
                                "status": "ERROR",
                                "time": 0.0,
                                "error": (
                                    f"Worker exited unexpectedly (code={code})",
                                    tail or f"Worker {wid} exited before returning a result for {task.path}",
                                ),
                            }
                        ],
                        task_log,
                    )
                    continue

                reply = json.loads(reply_line)
                records = list(reply.get("records") or [])
                _record_and_print(wid, task, records, task_log)
                if reply.get("cleanup_pending"):
                    # 发生超时残留任务时仅终止并重建该工作进程，确保其余任务继续执行。
                    _terminate_process_group(proc)
                    proc = None
        finally:
            if proc is not None:
                _shutdown_worker(wid, proc)

    print("=" * 60)
    print(f"Parallel tester starting with {worker_count} workers for {total_tasks} tasks...")
    print("=" * 60, flush=True)

    try:
        threads = [
            threading.Thread(target=_worker_thread, args=(wid,), name=f"test-worker-{wid}")
            for wid in range(worker_count)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    finally:
        _kill_all_workers()
        if in_main_thread:
            signal.signal(signal.SIGINT, prev_sigint)
            if hasattr(signal, "SIGTERM"):
                signal.signal(signal.SIGTERM, prev_sigterm)

    ordered_func_records: list[dict[str, Any]] = []
    for order_idx in sorted(func_results_by_order):
        ordered_func_records.extend(func_results_by_order[order_idx])

    all_records = [*registry_records, *ordered_func_records]
    total = len(all_records)
    passed = sum(1 for rec in all_records if rec.get("status") == "PASS")
    failed = sum(1 for rec in all_records if rec.get("status") in {"FAIL", "ERROR", "TIMEOUT"})
    skipped = sum(1 for rec in all_records if rec.get("status") == "SKIP")
    sum_cost = sum(float(rec.get("time", 0.0)) for rec in all_records)
    wall_cost = time.perf_counter() - wall_started

    if failed:
        print("=" * 60)
        print(f"FAILED SUMMARY ({failed}):")
        for rec in all_records:
            if rec.get("status") not in {"FAIL", "ERROR", "TIMEOUT"}:
                continue
            detail = rec.get("failure") or rec.get("error") or ("Failed", "")
            print(f"  - {rec['name']}: {detail[0]}")
            if detail[1]:
                first_lines = "\n".join(str(detail[1]).splitlines()[:12])
                print(f"    {first_lines}")

    print("=" * 60)
    print(f"TOTAL: {total}")
    if passed:
        print(f"PASSED: {passed}")
    if skipped:
        print(f"SKIPPED: {skipped}")
    if failed:
        print(f"FAILED: {failed}")
    print(f"TIME COST: {sum_cost:.06f}s (WALL: {wall_cost:.02f}s, WORKERS: {worker_count})")
    print("=" * 60, flush=True)

    try:
        if is_ci:
            junit_env = os.environ.get(JUNIT_PATH_ENV, "").strip()
            junit_output = Path(junit_env).expanduser().resolve() if junit_env else output_root / "junit.xml"
            _build_junit_xml(registry_records, ordered_func_records, junit_output)
            print(f"JUnit XML report generated: {junit_output}", flush=True)
        if options.coverage:
            _combine_coverage(coverage_dir, output_root, is_ci=is_ci)
    finally:
        shutil.rmtree(pool_tmp, ignore_errors=True)

    if cancel_event.is_set():
        return 130
    return 1 if is_ci and (failed > 0 or total == 0) else (1 if failed > 0 else 0)


def _evaluate_func_result(fn_name: str, res: dict[str, Any], *, is_ci: bool) -> dict[str, Any]:
    elapsed = float(res.get("time_cost", 0.0) or 0.0)
    if res.get("skipped"):
        return {"name": fn_name, "status": "SKIP", "time": elapsed, "skipped": "Test skipped", "subtests": []}
    if res.get("timeout"):
        timeout_limit = res.get("timeout_limit")
        active_test = res.get("active_test")
        completed_tests = res.get("completed_tests", 0)
        detail = f"No progress for {timeout_limit} seconds after {completed_tests} completed subtests"
        if active_test:
            detail += f"\nActive subtest: {active_test}"
        if res.get("cleanup_pending"):
            detail += "\nCancellation cleanup exceeded its deadline"
        return {
            "name": fn_name,
            "status": "TIMEOUT",
            "time": elapsed,
            "failure": ("Function test timeout", detail),
            "subtests": [],
        }
    if res.get("error"):
        return {
            "name": fn_name,
            "status": "ERROR",
            "time": elapsed,
            "error": ("Test error", res.get("error", "Unknown error")),
            "subtests": [],
        }

    entries = res.get("entries") or []
    if not entries:
        return {"name": fn_name, "status": "SKIP", "time": elapsed, "skipped": "No inputs registered", "subtests": []}

    results = res.get("results") or []
    func_pass = True
    func_error_msgs: list[str] = []
    for item in results:
        type_ = item.get("type")
        inp = item.get("input")
        if "timeout" in item:
            func_pass = False
            func_error_msgs.append(f"Test timeout for input: {inp}" if type_ == "integration" else "Test timeout")
            break
        if "traceback" in item:
            func_pass = False
            func_error_msgs.append(str(item.get("traceback", "Unknown error")))
            if type_ == "integration":
                break
            continue
        if item.get("match"):
            continue
        expected = item.get("expected")
        if expected is None and is_ci:
            continue
        action = item.get("action") or []
        fmted = "\n".join(action) if action else "[NO OUTPUT]"
        func_pass = False
        func_error_msgs.append(f"Expected: {expected}\nActual: {fmted}")
        break

    subtests: list[dict[str, Any]] = []
    for failed_result in results:
        if failed_result.get("match") or "traceback" not in failed_result:
            continue
        subtest_name = failed_result.get("note") or getattr(
            failed_result.get("expected"), "__name__", str(failed_result.get("expected"))
        )
        tb = str(failed_result.get("traceback", "Unknown error"))
        if failed_result.get("type") == "integration":
            subtests.append(
                {"name": f"{fn_name}::{subtest_name}", "time": elapsed, "error": ("Test execution error", tb)}
            )
        else:
            exc_type = failed_result.get("exception_type", "Exception")
            subtests.append(
                {
                    "name": f"{fn_name}::{subtest_name}",
                    "time": elapsed,
                    "failure": (f"Subtest raised {exc_type}", tb),
                }
            )

    if func_pass:
        return {"name": fn_name, "status": "PASS", "time": elapsed, "subtests": subtests}
    return {
        "name": fn_name,
        "status": "FAIL",
        "time": elapsed,
        "failure": ("Function test failed", "\n".join(func_error_msgs)),
        "subtests": subtests,
    }


def _redirect_stdio(target_path: Path) -> int:
    sys.stdout.flush()
    sys.stderr.flush()
    fd = os.open(str(target_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.dup2(fd, 1)
    os.dup2(fd, 2)
    os.close(fd)
    return 0


def _run_worker_main() -> int:
    # 先复制原始 stdout 为私有非继承描述符，确保测试日志与子进程输出不会破坏协议流。
    proto_fd = os.dup(1)
    os.set_inheritable(proto_fd, False)
    proto_out = os.fdopen(proto_fd, "w", encoding="utf-8", buffering=1)

    instance_dir = Path(os.environ.get(INSTANCE_DIR_ENV, tempfile.gettempdir()))
    bootstrap_log = instance_dir.parent / "bootstrap.log"
    bootstrap_log.parent.mkdir(parents=True, exist_ok=True)
    _redirect_stdio(bootstrap_log)

    import asyncio
    import importlib.util
    import inspect
    import traceback

    from akaribot.testing import runner
    from akaribot.testing.process import run_case_entry, run_function_entry
    from akaribot.testing.tasks import cancel_orphan_tasks

    runner.cache_path.mkdir(parents=True, exist_ok=True)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loaded_modules: dict[str, Any] = {}
    pristine_runtime = False

    def _send(payload: dict[str, Any]) -> None:
        proto_out.write(json.dumps(payload, ensure_ascii=False) + "\n")
        proto_out.flush()

    _send({"event": "ready", "pid": os.getpid()})

    exit_code = 0
    try:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            cmd = json.loads(line)
            op = cmd.get("op")

            if op == "shutdown":
                break

            if op == "run_registry":
                log_path = Path(cmd["log_path"])
                _redirect_stdio(log_path)
                is_ci = bool(cmd.get("is_ci", True))
                records: list[dict[str, Any]] = []
                cleanup_pending = False
                try:
                    if loop.run_until_complete(runner.init_db()):
                        loop.run_until_complete(
                            runner.load_modules(show_logs=False, monkey_patches={"Random": runner.Random()})
                        )
                        registry = runner.get_registry()
                        if not registry:
                            pristine_runtime = True
                        for idx, entry in enumerate(registry, 1):
                            results = loop.run_until_complete(run_case_entry(entry, is_ci, skip_setup=(idx == 1)))
                            for sub_idx, item in enumerate(results, 1):
                                tcost = float(item.get("time_cost", 0.0) or 0.0)
                                case_name = f"TEST{idx}_{sub_idx}"
                                if "timeout" in item:
                                    records.append(
                                        {
                                            "name": case_name,
                                            "classname": f"RegistryTest.{idx}",
                                            "status": "FAIL",
                                            "time": tcost,
                                            "failure": ("Test timeout", f"Input: {item.get('input')}"),
                                        }
                                    )
                                elif "traceback" in item:
                                    records.append(
                                        {
                                            "name": case_name,
                                            "classname": f"RegistryTest.{idx}",
                                            "status": "ERROR",
                                            "time": tcost,
                                            "error": ("Test execution error", str(item.get("traceback", ""))),
                                        }
                                    )
                                else:
                                    expected = item.get("expected")
                                    if isinstance(expected, runner.Expectation):
                                        matched = loop.run_until_complete(expected.match(item))
                                        if matched:
                                            records.append(
                                                {
                                                    "name": case_name,
                                                    "classname": f"RegistryTest.{idx}",
                                                    "status": "PASS",
                                                    "time": tcost,
                                                }
                                            )
                                        else:
                                            action = "\n".join(item.get("action") or []) or "[NO OUTPUT]"
                                            records.append(
                                                {
                                                    "name": case_name,
                                                    "classname": f"RegistryTest.{idx}",
                                                    "status": "FAIL",
                                                    "time": tcost,
                                                    "failure": (
                                                        "Assertion failed",
                                                        f"Expected: {expected}\nActual: {action}",
                                                    ),
                                                }
                                            )
                                    elif is_ci:
                                        records.append(
                                            {
                                                "name": case_name,
                                                "classname": f"RegistryTest.{idx}",
                                                "status": "SKIP",
                                                "time": tcost,
                                                "skipped": "Manual review required (unavailable in CI)",
                                            }
                                        )
                except Exception:
                    records.append(
                        {
                            "name": "registry_runner",
                            "classname": "RegistryTest.0",
                            "status": "ERROR",
                            "time": 0.0,
                            "error": ("Registry execution error", traceback.format_exc()),
                        }
                    )
                    cleanup_pending = True
                _redirect_stdio(bootstrap_log)
                _send({"event": "registry_result", "records": records, "cleanup_pending": cleanup_pending})
                if cleanup_pending:
                    exit_code = 2
                    break
                continue

            if op == "run_func":
                path = str(cmd["path"])
                func_name = cmd.get("func")
                cases = tuple(cmd.get("cases") or ())
                is_ci = bool(cmd.get("is_ci", True))
                log_path = Path(cmd["log_path"])
                _redirect_stdio(log_path)

                records = []
                cleanup_pending = False
                mod = loaded_modules.get(path)
                if mod is None:
                    mod_key = runner._test_module_key(path)
                    spec = importlib.util.spec_from_file_location(mod_key, path)
                    if not spec or not spec.loader:
                        records.append(
                            {
                                "name": Path(path).name,
                                "classname": "TestCollection",
                                "collection_error": True,
                                "status": "ERROR",
                                "time": 0.0,
                                "error": ("Test file resolution error", f"Failed resolving tests file {path}."),
                            }
                        )
                    else:
                        mod = importlib.util.module_from_spec(spec)
                        try:
                            sys.modules[spec.name] = mod
                            spec.loader.exec_module(mod)
                            loaded_modules[path] = mod
                        except Exception:
                            records.append(
                                {
                                    "name": Path(path).name,
                                    "classname": "TestCollection",
                                    "collection_error": True,
                                    "status": "ERROR",
                                    "time": 0.0,
                                    "error": ("Test file import error", traceback.format_exc()),
                                }
                            )
                            mod = None

                if mod is not None:
                    targets: list[Any] = []
                    if func_name:
                        fn = getattr(mod, func_name, None)
                        if fn is not None and callable(fn):
                            targets.append(fn)
                        else:
                            records.append(
                                {
                                    "name": func_name,
                                    "classname": "TestCollection",
                                    "collection_error": True,
                                    "status": "ERROR",
                                    "time": 0.0,
                                    "error": ("Test entry missing", f"{func_name} not found in {path}"),
                                }
                            )
                    else:
                        for _, fn in inspect.getmembers(mod, inspect.isfunction):
                            if not getattr(fn, "_func_case", False):
                                continue
                            if cases and not any(needle in fn.__name__ for needle in cases):
                                continue
                            targets.append(fn)

                    for fn in targets:
                        try:
                            res = loop.run_until_complete(run_function_entry(fn, is_ci, skip_setup=pristine_runtime))
                        except Exception as exc:
                            res = {"error": repr(exc)}
                        pristine_runtime = False
                        records.append(_evaluate_func_result(fn.__name__, res, is_ci=is_ci))
                        if res.get("cleanup_pending"):
                            cleanup_pending = True
                            break

                _redirect_stdio(bootstrap_log)
                _send(
                    {
                        "event": "result",
                        "order": cmd["order"],
                        "records": records,
                        "cleanup_pending": cleanup_pending,
                    }
                )
                if cleanup_pending:
                    exit_code = 2
                    break
    finally:
        try:
            loop.run_until_complete(cancel_orphan_tasks())
            loop.run_until_complete(runner.close_db())
        except Exception:
            pass
        if runner._coverage_instance is not None:
            try:
                runner._coverage_instance.stop()
                runner._coverage_instance.save()
            except Exception:
                pass
        try:
            _send({"event": "bye"})
        except Exception:
            pass
        runner.cleanup_test_environment()
        sys.stdout.flush()
        sys.stderr.flush()
        proto_out.flush()
        # 防止模块残留非守护线程阻塞工作进程退出。
        os._exit(exit_code)


def cli_main(argv: Sequence[str] | None = None) -> int:
    """``python -m akaribot.testing`` 命令行入口，并发模式下跳过主进程 core 导入。

    :param argv: 可选命令行参数，默认读取 ``sys.argv[1:]``。
    :return: 进程退出码。
    """
    options = parse_options(argv)
    is_ci = os.environ.get("CI", "0") == "1" or options.ci
    repo_root = resolve_repo_root()
    tests_path = resolve_tests_path(repo_root)
    pyfiles = collect_test_files(
        options.paths,
        repo_root,
        tests_path,
        test_filter=os.environ.get(TEST_FILTER_ENV, ""),
    )
    if options.paths and not pyfiles:
        print(f"ERROR: 位置参数未匹配到任何测试文件：{'、'.join(options.paths)}", file=sys.stderr)
        return 1

    output_root = repo_root if repo_root is not None else Path.cwd()
    tasks = discover_tasks(pyfiles, cases=options.cases, junit_path=output_root / "junit.xml")
    is_tty = bool(getattr(sys.stdin, "isatty", lambda: False)())
    worker_count = resolve_worker_count(options.workers, len(tasks), is_ci=is_ci, is_tty=is_tty)

    if worker_count > 1:
        return run_parallel(
            options,
            tasks,
            worker_count,
            repo_root=repo_root,
            tests_path=tests_path,
            is_ci=is_ci,
            run_registry=not options.paths and not options.cases,
        )

    from . import runner

    return runner.run(argv)


if __name__ == "__main__":
    if "--worker" in sys.argv[1:]:
        raise SystemExit(_run_worker_main())
    raise SystemExit(cli_main())


__all__ = [
    "RunOptions",
    "TaskSpec",
    "build_worker_env",
    "cli_main",
    "collect_test_files",
    "discover_tasks",
    "estimate_task_weight",
    "load_junit_durations",
    "parse_options",
    "parse_workers",
    "prescan_mode_flags",
    "resolve_repo_root",
    "resolve_tests_path",
    "resolve_worker_count",
    "run_parallel",
    "schedule_lpt",
    "source_import_roots",
]
