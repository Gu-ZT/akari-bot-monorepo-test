# 测试框架

`akaribot.testing` 是 AkariBot 的测试框架，提供自研运行器与 pytest 插件 2 种运行入口。两者共用用例写法、匹配器、环境隔离与模拟组件，区别在于收集方式与报告输出。

日常开发通常按场景选择入口：

- 调试单个测试文件或测试函数时，请使用 `python -m akaribot.testing.run_one`，启动最快。
- 运行仓库级脚本测试或指定包内用例时，请使用 `pytest`。
- 运行完整集成测试与包内测试用例时，请使用 `python -m akaribot.testing` 或 `akaribot test --ci`。

2 种测试前端的对应入口与适用场景如下：

| 前端 | 入口 | 适用场景 |
| --- | --- | --- |
| 自研运行器 | `python -m akaribot.testing`、根目录 `tester.py` | 集成用例与包内用例 |
| pytest 插件 | `pytest .agents/scripts/tests .github/scripts/tests tools/tests` 或 `pytest packages/<包名>/tests` | 仓库级脚本测试与包内用例 |

根目录 `conftest.py` 在导入阶段初始化测试环境，并注册 pytest 插件。

## 运行入口

在克隆的源码仓库中运行全量测试：

```sh
CI=1 PYTHONIOENCODING=UTF-8 .venv/bin/python -m akaribot.testing
```

根目录 `tester.py` 是兼容实现。该脚本会将调用转发至同一运行器，参数与行为一致。

单元测试由 pytest 执行，运行命令如下：

```sh
CI=1 .venv/bin/python -m pytest .agents/scripts/tests .github/scripts/tests tools/tests
CI=1 .venv/bin/python -m pytest packages/<包名>/tests
```

包安装至实例后，也可以使用以下 CLI 命令：

```sh
akaribot test --ci
akaribot test packages/akari-bot-core/tests/test_registry.py --ci
```

`akaribot test` 先确认实例环境中能导入 `akaribot.testing`，缺少该包时提示安装 `akari-bot-testing`。无法识别的参数原样传递给运行器。

## 运行器选项

- `paths`：仅运行指定的测试文件或目录。相对路径按仓库根目录解析，传入目录时递归收集 `*.py`。省略时按默认范围收集。
- `--case <子串>`：仅运行名称包含该子串的 `@func_case`，可多次指定。未找到匹配项时记录一次失败结果。
- `--ci`：CI 模式，跳过需要人工复核的用例。
- `--coverage`：收集覆盖率。
- `-j / --workers <N|auto>`：并发工作进程数，接受正整数或 `auto`。传入 `-j 1` 强制单进程串行执行。仅存在 1 个任务，或未指定该选项且处于非 CI 交互终端时，自动以单进程执行。

在非交互终端或 `CI=1` 且待执行任务多于 1 个时，运行器默认按 `auto` 启用多进程并发，进程数为 CPU 核数与任务数的较小值。

多进程并发模式以 `@func_case` 入口为单位，采用最长耗时优先（LPT）动态队列调度。调度器优先读取已有 `junit.xml` 中的历史耗时，无历史记录时按启发式权重估算。

每个工作进程使用独立的实例、配置、日志、语言快照缓存、Matplotlib 与覆盖率临时目录。全部完成后，主进程汇总输出标准 `junit.xml` 与覆盖率报告。

运行器在导入阶段识别 `--ci` 与 `--coverage`。环境变量 `CI=1` 与 `COVERAGE=1` 具有相同效果。

## 收集范围

运行器按以下范围收集测试文件：

- 源码仓库中的 `packages/*/tests/` 与 `packages/*/*/tests/`，跳过 `helpers/` 辅助进程目录以及名称以 `_` 或 `.` 开头的辅助模块。
- 设置 `AKARI_TEST_FILTER` 后，仅保留路径包含该子串的测试文件。

测试文件按归属目录存放：

- 包内单元与集成测试存放在 `packages/<包名>/tests/` 与 `packages/<分类>/<包名>/tests/`。
- 包级 HTTP 与 WebRender 录制数据存放在 `packages/<分类>/<包名>/tests/fixtures/{http,webrender}/`。
- RPC 辅助进程存放在 `packages/akari-bot-core/tests/helpers/`。
- 仓库级脚本测试存放在 `.agents/scripts/tests/`、`.github/scripts/tests/` 与 `tools/tests/`。

## CI 模式

自动化运行必须设置 `CI=1` 或指定 `--ci`。未指定 `expected` 的用例与交互输入耗尽的用例在非 CI 模式下会调用 `input()`，从而在非交互终端中阻塞。

CI 模式跳过人工复核，交互输入不足时直接判定为失败。`CI=1` 时测试时限系数默认为 10，可以通过 `AKARI_TEST_TIME_SCALE` 覆盖。

CI 模式下全量测试结束后，运行器会在输出根目录生成 `junit.xml`（在源码仓库中运行时为仓库根目录）。存在失败用例或未收集到用例时，进程返回非 0 退出码。

## 覆盖率

启用覆盖率后，运行器会输出控制台报告与 `htmlcov/index.html`，并在 CI 模式下额外生成 `coverage.xml`。运行环境需要安装 `coverage`。

## 准备阶段耗时

设置 `AKARI_TEST_SETUP_TIMING=1` 后，每个入口在准备完成时打印一行 `[SETUP]` 日志，用于定位启动耗时过长问题与后台负载：

- 总耗时部分分别记录关闭数据库、初始化数据库与加载模块的耗时。
- 数据库耗时细分为 `db_fetch`（查找模型）、`db_import`（导入模型）、`db_init`（建立连接）、`db_schema`（创建数据表）与 `db_models`（模型模块数）。
- 进程负载包含 `cpu`（累计 CPU 时间）、`threads`、`tasks` 与 `top_threads`。

## pytest 前端

pytest 插件将每个 `@func_case` 收集为独立用例，并将 `Tester` 替换为 `PytestTester`。子测试失败时，该 pytest 用例直接判定为失败，跳过自研运行器的结果汇总。

- 全部用例在同一 pytest 会话级事件循环中执行，与生产环境中数据库连接、HTTP 客户端与队列节点的绑定方式一致。
- 单个用例的超时时间可通过 `@pytest.mark.akari_timeout` 或 `AKARI_TEST_TIMEOUT` 指定。默认超时为 120 秒乘以时限系数（系数上限为 5）。
- `tester` Fixture 提供 `PytestTester`，供 pytest 风格用例使用。

## 单入口运行

开发阶段若仅需运行单个测试文件或单个入口函数，可执行以下命令：

```sh
CI=1 PYTHONIOENCODING=UTF-8 .venv/bin/python -m akaribot.testing.run_one packages/akari-bot-core/tests/test_registry.py
CI=1 PYTHONIOENCODING=UTF-8 .venv/bin/python -m akaribot.testing.run_one packages/akari-bot-core/tests/test_message.py test_message_chain
```

第二个参数为入口函数名称，省略时运行该文件中全部以 `test_` 开头的入口函数。该模块强制启用 CI 模式，结束时调用 `os._exit` 退出，避免框架残留的后台任务阻塞进程。

该模块跳过 JUnit 报告生成，且仅适用于自动化验证用例（需要 `expected=None` 人工复核的用例，请使用完整运行器）。

## 环境隔离

运行器在导入阶段建立隔离环境，这一步必须先于任何 `akaribot.core` 导入：

- 环境变量 `AKARI_CONFIG_PATH` 指向临时目录，测试结束后自动清理。运行器生成最小配置并补全模板默认值，同时覆盖 `config.enable_petal=True`、`config.enable_tos=False` 与 `jobqueue.jobqueue_backend="database"`。
- 环境变量 `AKARI_UNION_MERGE_LOGS_PATH` 默认指向临时目录，用于保存 Union 合并日志，测试结束后自动清理。外部明确设置该环境变量时优先采用外部值。
- 环境变量 `AKARI_BOT_I18N_CACHE_DIR` 默认指向临时目录，用于保存语言快照缓存，测试结束后自动清理。外部明确设置该环境变量时优先采用外部值。
- 数据库使用内存 SQLite，在每个测试函数执行前重新构建。
- HTTP 与 WebRender 的录制数据从各包的 `tests/fixtures/{http,webrender}/` 目录自动发现并回放，默认拦截未录制的网络请求。设置 `AKARI_TEST_ALLOW_LIVE_HTTP=1` 时放行未录制的请求。

需要留存合并日志时，将 `AKARI_UNION_MERGE_LOGS_PATH` 指向待保存的目录即可。

## 编写用例

用例写法、匹配器、Fixture 与常见陷阱参见[编写用例](writing-tests.md)。
