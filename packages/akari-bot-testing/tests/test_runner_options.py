"""测试运行器命令行选项的单元测试，覆盖筛选、并发、CI 与覆盖率。

CLI 将路径、``--case``、``-j / --workers``、``--ci`` 与 ``--coverage`` 传入 ``sys.argv``，由 ``runner`` 解析。
``--ci`` 切换至 CI 模式（避免人工复核用例阻塞），``--coverage`` 启用覆盖率，位置参数与 ``--case`` 参与筛选。

``IS_CI`` 与 ``ENABLE_COVERAGE`` 在导入阶段读取，因此 2 个模式开关必须在导入前识别。
该文件同时验证参数解析、导入阶段取值、LPT 调度、环境隔离与多进程执行一致性。
"""

from concurrent.futures import ThreadPoolExecutor
import importlib
import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from akaribot.testing import Tester, func_case
from akaribot.testing import parallel, runner

REPO_ROOT = Path(__file__).resolve().parents[3]
SAMPLE = REPO_ROOT / ".agents" / "scripts" / "tests" / "test_check_versions.py"


def _test_parse_paths_and_cases():
    options = runner.parse_options(["a/b.py", "c/", "--case", "one", "--case", "two"])
    return options.paths == ("a/b.py", "c/") and options.cases == ("one", "two")


def _test_parse_mode_flags():
    plain = runner.parse_options([])
    both = runner.parse_options(["--ci", "--coverage"])
    return plain.ci is False and plain.coverage is False and both.ci is True and both.coverage is True


def _test_prescan_ignores_unrelated_arguments():
    ci, coverage = runner._prescan_mode_flags(["--ci", "--unknown", "some/path"])
    plain, none = runner._prescan_mode_flags(["some/path", "--case", "x"])
    return (ci, coverage) == (True, False) and (plain, none) == (False, False)


def _test_import_time_flags_follow_argv():
    script = (
        "import sys; sys.argv = ['akaribot.testing'] + {argv!r};"
        " from akaribot.testing import runner;"
        " print(runner.IS_CI, runner.ENABLE_COVERAGE)"
    )
    env = {**os.environ, "MPLCONFIGDIR": "/tmp/mplconfig"}
    env.pop("CI", None)
    env.pop("COVERAGE", None)
    argvs = ([], ["--ci"], ["--coverage"], ["--ci", "--coverage"])

    def _probe(argv: list[str]) -> str:
        proc = subprocess.run(
            [sys.executable, "-c", script.format(argv=argv)],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            env=env,
            timeout=180,
        )
        return proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else f"ERR {proc.stderr[-200:]}"

    # 4 次冷启动子进程互无依赖，并发执行以缩短总等待时间。
    with ThreadPoolExecutor(max_workers=len(argvs)) as pool:
        results = list(pool.map(_probe, argvs))
    return results == [
        "False False",
        "True False",
        "False True",
        "True True",
    ]


def _test_parse_workers_option_and_validation():
    default_opt = runner.parse_options([])
    short_opt = runner.parse_options(["-j", "4"])
    auto_opt = runner.parse_options(["--workers", "AUTO"])
    if not (default_opt.workers is None and short_opt.workers == 4 and auto_opt.workers == "auto"):
        return False

    for bad in ("0", "-2", "fast"):
        try:
            runner.parse_options(["-j", bad])
        except SystemExit as exc:
            if exc.code == 0:
                return False
        else:
            return False
    return True


def _test_resolve_worker_count_policy():
    return (
        parallel.resolve_worker_count(None, 10, is_ci=True, is_tty=True, cpu_count=8) == 8
        and parallel.resolve_worker_count(None, 4, is_ci=False, is_tty=False, cpu_count=8) == 4
        and parallel.resolve_worker_count(None, 10, is_ci=False, is_tty=True, cpu_count=8) == 1
        and parallel.resolve_worker_count(None, 1, is_ci=True, is_tty=False, cpu_count=8) == 1
        and parallel.resolve_worker_count("auto", 3, is_ci=False, is_tty=True, cpu_count=8) == 3
        and parallel.resolve_worker_count(1, 10, is_ci=True, is_tty=False, cpu_count=8) == 1
        and parallel.resolve_worker_count(6, 4, is_ci=False, is_tty=True, cpu_count=8) == 4
    )


def _test_lpt_schedule_prefers_junit_history():
    with tempfile.TemporaryDirectory(prefix="akari-lpt-") as raw:
        root = Path(raw)
        test_file = root / "test_sample.py"
        test_file.write_text(
            "from akaribot.testing import func_case\n\n"
            "@func_case\n"
            "async def test_alpha(tester):\n"
            "    return tester\n\n"
            "@func_case\n"
            "async def test_beta(tester):\n"
            "    return tester\n\n"
            "@func_case\n"
            "async def test_gamma(tester):\n"
            "    return tester\n",
            encoding="utf-8",
        )
        junit = root / "junit.xml"
        junit.write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<testsuites tests="3"><testsuite name="Function Tests" tests="3">'
            '<testcase name="test_alpha" classname="FunctionTest.1" time="0.200000" />'
            '<testcase name="test_beta" classname="FunctionTest.2" time="12.500000" />'
            '<testcase name="test_gamma" classname="FunctionTest.3" time="3.400000" />'
            "</testsuite></testsuites>\n",
            encoding="utf-8",
        )
        tasks = parallel.discover_tasks([str(test_file)], junit_path=junit)
        ordered = parallel.schedule_lpt(tasks)
        return [task.func_name for task in tasks] == ["test_alpha", "test_beta", "test_gamma"] and [
            task.func_name for task in ordered
        ] == ["test_beta", "test_gamma", "test_alpha"]


def _test_worker_env_isolates_all_required_paths():
    with tempfile.TemporaryDirectory(prefix="akari-worker-env-") as raw:
        root = Path(raw)
        env0 = parallel.build_worker_env(
            0,
            root / "w0",
            base_env={"PATH": os.environ.get("PATH", "")},
            repo_root=REPO_ROOT,
            tests_path=REPO_ROOT / "tests",
            is_ci=True,
            coverage_file=root / "cov" / ".coverage.0",
        )
        env1 = parallel.build_worker_env(
            1,
            root / "w1",
            base_env={"PATH": os.environ.get("PATH", "")},
            repo_root=REPO_ROOT,
            tests_path=REPO_ROOT / "tests",
            is_ci=True,
            coverage_file=root / "cov" / ".coverage.1",
        )
        isolated_keys = (
            "AKARI_INSTANCE_DIR",
            "AKARIBOT_HOME",
            "AKARIBOT_CACHE_DIR",
            "AKARI_CONFIG_PATH",
            "AKARI_UNION_MERGE_LOGS_PATH",
            "AKARI_BOT_I18N_CACHE_DIR",
            "MPLCONFIGDIR",
            "COVERAGE_FILE",
        )
        for key in isolated_keys:
            if not env0.get(key) or not env1.get(key) or env0[key] == env1[key]:
                return False
        return (
            env0["AKARI_REPO_ROOT"] == str(REPO_ROOT)
            and env1["AKARI_REPO_ROOT"] == str(REPO_ROOT)
            and env0["AKARI_TESTS_PATH"] == str(REPO_ROOT / "tests")
            and env1["AKARI_TESTS_PATH"] == str(REPO_ROOT / "tests")
            and env0["COVERAGE"] == "1"
            and env1["COVERAGE"] == "1"
        )


def _junit_signature(junit_path: Path) -> list[tuple[str, str, str | None, str | None]]:
    root = ET.parse(junit_path).getroot()
    rows: list[tuple[str, str, str | None, str | None]] = []
    for tc in root.iter("testcase"):
        failure = tc.find("failure")
        error = tc.find("error")
        rows.append(
            (
                tc.attrib.get("name", ""),
                tc.attrib.get("classname", ""),
                failure.attrib.get("message") if failure is not None else None,
                error.attrib.get("message") if error is not None else None,
            )
        )
    return rows


def _test_parallel_and_serial_match_junit_and_isolate_workers():
    with tempfile.TemporaryDirectory(prefix="akari-parallel-e2e-") as raw:
        root = Path(raw)
        serial_dump_dir = root / "env_dumps_serial"
        parallel_dump_dir = root / "env_dumps_parallel"
        serial_dump_dir.mkdir()
        parallel_dump_dir.mkdir()
        sample_file = root / "test_parallel_sample.py"
        sample_file.write_text(
            "import json, os\n"
            "from pathlib import Path\n"
            "from akaribot.testing import Tester, func_case\n\n"
            "KEYS = ('AKARI_INSTANCE_DIR', 'AKARIBOT_HOME', 'AKARI_CONFIG_PATH',\n"
            "        'AKARI_BOT_I18N_CACHE_DIR', 'MPLCONFIGDIR')\n\n"
            "def _record(name):\n"
            "    dump_dir = Path(os.environ['AKARI_TEST_DUMP_DIR'])\n"
            "    data = {k: os.environ.get(k, '') for k in KEYS}\n"
            "    data['pid'] = os.getpid()\n"
            "    (dump_dir / f'{name}.json').write_text(json.dumps(data), encoding='utf-8')\n"
            "    return True\n\n"
            "@func_case\n"
            "async def test_pass_one(tester: Tester):\n"
            "    await tester.test(lambda: _record('pass_one'), '记录隔离环境 1')\n"
            "    return tester\n\n"
            "@func_case\n"
            "async def test_pass_two(tester: Tester):\n"
            "    await tester.test(lambda: _record('pass_two'), '记录隔离环境 2')\n"
            "    return tester\n\n"
            "@func_case\n"
            "async def test_expected_failure(tester: Tester):\n"
            "    await tester.test(lambda: False, '预期失败断言')\n"
            "    return tester\n",
            encoding="utf-8",
        )
        serial_xml = root / "serial.xml"
        parallel_xml = root / "parallel.xml"
        base_env = {**os.environ, "CI": "1", "AKARI_REPO_ROOT": str(REPO_ROOT)}
        base_env.pop("COVERAGE", None)
        base_env.pop("COVERAGE_FILE", None)

        def _invoke(spec: tuple[str, Path, Path]) -> subprocess.CompletedProcess[str]:
            workers, xml_out, dump_dir = spec
            env = {
                **base_env,
                "AKARI_TEST_JUNIT_PATH": str(xml_out),
                "AKARI_TEST_DUMP_DIR": str(dump_dir),
            }
            return subprocess.run(
                [sys.executable, "-m", "akaribot.testing", "--ci", "-j", workers, str(sample_file)],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                env=env,
                timeout=180,
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            serial_proc, parallel_proc = list(
                pool.map(
                    _invoke,
                    [("1", serial_xml, serial_dump_dir), ("2", parallel_xml, parallel_dump_dir)],
                )
            )

        if serial_proc.returncode != 1 or parallel_proc.returncode != 1:
            return False
        if not serial_xml.is_file() or not parallel_xml.is_file():
            return False
        if _junit_signature(serial_xml) != _junit_signature(parallel_xml):
            return False
        if "FAILED SUMMARY (1):" not in parallel_proc.stdout or "test_expected_failure" not in parallel_proc.stdout:
            return False

        dumped = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(parallel_dump_dir.glob("*.json"))]
        if len(dumped) != 2:
            return False
        for item in dumped:
            if not item.get("AKARI_INSTANCE_DIR") or item["AKARI_INSTANCE_DIR"] == str(REPO_ROOT):
                return False
            if not item.get("AKARIBOT_HOME"):
                return False
        return True


def _test_explicit_path_selects_single_file():
    files = runner._explicit_test_files.__wrapped__ if hasattr(runner._explicit_test_files, "__wrapped__") else None
    original = runner.OPTIONS
    try:
        runner.OPTIONS = runner.RunOptions(paths=(str(SAMPLE),))
        collected = runner._collect_test_files()
    finally:
        runner.OPTIONS = original
    return files is None and collected == [str(SAMPLE.resolve())]


def _test_directory_path_expands_to_python_files():
    with tempfile.TemporaryDirectory(prefix="akari-testing-opts-") as raw:
        root = Path(raw)
        (root / "nested").mkdir()
        (root / "test_a.py").write_text("", encoding="utf-8")
        (root / "nested" / "test_b.py").write_text("", encoding="utf-8")
        (root / "notes.txt").write_text("", encoding="utf-8")
        original = runner.OPTIONS
        try:
            runner.OPTIONS = runner.RunOptions(paths=(str(root),))
            collected = runner._collect_test_files()
        finally:
            runner.OPTIONS = original
    return len(collected) == 2 and all(path.endswith(".py") for path in collected)


def _test_unmatched_path_yields_nothing():
    original = runner.OPTIONS
    try:
        runner.OPTIONS = runner.RunOptions(paths=("packages/akari-bot-core/tests/definitely_absent.py",))
        collected = runner._collect_test_files()
    finally:
        runner.OPTIONS = original
    return collected == []


def _test_default_collection_is_unchanged_without_paths():
    original = runner.OPTIONS
    try:
        runner.OPTIONS = runner.RunOptions()
        collected = runner._collect_test_files()
    finally:
        runner.OPTIONS = original
    return len(collected) > 10 and any(path.endswith("test_check_versions.py") for path in collected)


def _test_cli_test_command_passes_modes_as_environment():
    source = (REPO_ROOT / "packages" / "akari-bot-cli" / "akaribot" / "cli" / "commands" / "test.py").read_text(
        encoding="utf-8"
    )
    return 'env["CI"] = "1"' in source and 'env["COVERAGE"] = "1"' in source and "run_module(" in source


def _reload_runner():
    return importlib.reload(runner)


@func_case
async def test_testing_options(tester: Tester):
    """akaribot.testing.runner 命令行选项与筛选测试"""
    await tester.test(_test_parse_paths_and_cases, "位置参数与 --case 收集")
    await tester.test(_test_parse_mode_flags, "--ci 与 --coverage 各自独立")
    await tester.test(_test_parse_workers_option_and_validation, "-j / --workers 参数解析与无效值拦截")
    await tester.test(_test_resolve_worker_count_policy, "默认与指定并发数的计算策略")
    await tester.test(_test_lpt_schedule_prefers_junit_history, "LPT 调度优先使用历史 JUnit 耗时")
    await tester.test(_test_worker_env_isolates_all_required_paths, "工作进程 8 项隔离环境变量完整独立")
    await tester.test(_test_prescan_ignores_unrelated_arguments, "预扫描忽略无关参数")
    await tester.test(_test_import_time_flags_follow_argv, "导入阶段取值跟随 argv")
    await tester.test(_test_explicit_path_selects_single_file, "指定文件路径时仅收集该文件")
    await tester.test(_test_directory_path_expands_to_python_files, "指定目录时递归收集 *.py 文件")
    await tester.test(_test_unmatched_path_yields_nothing, "不存在的路径返回空列表")
    await tester.test(_test_default_collection_is_unchanged_without_paths, "无位置参数时从默认根目录收集")
    await tester.test(_test_cli_test_command_passes_modes_as_environment, "CLI 通过环境变量传递模式")
    await tester.test(_test_parallel_and_serial_match_junit_and_isolate_workers, "串行与并行 JUnit 一致且环境隔离")
    return tester
