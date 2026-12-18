# 测试

本文记录用例的编写规范与运行方式。框架细节参见 `packages/akari-bot-testing/akaribot/testing/docs/index.md` 与 `packages/akari-bot-testing/akaribot/testing/docs/writing-tests.md`。

测试数量本身也是维护成本，每个用例都需要随代码演进同步修改。冗余用例会延长 CI 运行时间，并掩盖真实的失败信息。新增测试前先确认删除该用例会遗漏哪个真实缺陷，无法说明时不要编写。

## 运行

- 单元测试由 pytest 收集，使用 `.venv/bin/python -m pytest tests/unit` 运行。集成与包内用例由 `akaribot.testing` 运行，根目录 `tester.py` 是其兼容入口。
- 本机仅运行与改动相关的入口（`.venv/bin/python tests/run_one.py <包内用例路径> [入口名称]`），全量测试留给 CI 执行。
- 必须设置 `CI=1`，否则运行器中无 `Expectation` 的用例会调用 `input()` 等待人工复核。设置 `CI=1` 时这些用例转为 SKIP，全量测试运行结束后输出 `junit.xml`。
- 并发执行通过 `-j / --workers <N|auto>` 控制（`python -m akaribot.testing` 与 `akaribot test` 均支持，接受正整数或 `auto`）。非交互模式或 `CI=1` 下待执行入口多于 1 个时默认启用 `auto`，交互模式或单入口回退为 `1`，传入 `-j 1` 可强制单进程串行。
- pytest 前端的单个用例超时时间通过 `@pytest.mark.akari_timeout` 或 `AKARI_TEST_TIMEOUT` 调整。测试中途需要重建内存数据库与模块注册表时请求 `fresh_db` fixture。
- 全量测试的失败清单必须与基准按名称一一对应，基准是 `.agents/scripts/test_baseline.txt`，通过 `.agents/scripts/check_test_baseline.py` 对比。只读测试使用独立的基准文件 `.agents/scripts/test_baseline_readonly.txt`。
- CI 通过 `.github/scripts/test_shard.py` 按加权最长耗时优先（LPT）策略将用例拆分为多个分片并行执行，支持传入 `--junit` 复用历史耗时。各分片的 JUnit 报告合并后与同一份基准对比，因此基准不随分片数量变化。
- 避免使用固定 `sleep` 等待，需要超时等待时改用 `akaribot.testing.timing.TIME_SCALE`。

## 编写

- 先搜索再编写。新增前使用 `grep` 检查现有测试是否已覆盖同一行为。已覆盖则扩展原用例，避免新建用例。
- 改动行为时应同步替换旧测试，避免新旧并存。删除功能必须同时删除对应测试与 `tests/fixtures/` 中未被引用的 fixture。
- 仅检查可观察行为，包括返回值、发出的消息、持久化结果、权限与安全判定，避免检查模拟对象的调用次数、私有属性、私有函数或日志原文。
- 以下内容可省略测试：构造器与默认值、常量、getter/setter、标准库或第三方库的直接转发，以及仅验证无异常的基本检查用例。
- 一个行为一个用例。同一行为的不同输入变体应在同一用例内通过循环或参数表覆盖，避免为每个变体单独注册 `tester.test`。
- 修复缺陷时，仅在现有测试未覆盖该场景时补充回归用例，并放入该功能原有的测试文件中。
- 避免编写重复的对称用例。代码路径相同的对称场景（如发送方与目标方、群聊与私聊、各平台各一份“缺失媒体被跳过”）仅需测试其一。仅当代码路径确实存在分支差异时才分别覆盖。
- 安全与权限判定、数据迁移与一致性、并发与锁，以及每个功能的主路径必须保留，禁止为精简而删除。
- 每个 `_test_` 函数必须被 `tester.test` 注册，未注册的函数永远不会运行，属于无效代码。
- 按主题组织文件，一个功能（模块、适配器、子系统）对应一个测试文件，新增用例直接追加至该文件中，避免新建 `test_more_*`、`test_*_more`、`test_*_fixes` 这类零散补充文件。
- 包内用例存放在 `packages/<包名>/tests/`，命名与根目录 `tests/` 保持一致。
- 集成测试（位于根目录 `tests/integration/`）为每条命令仅保留一条主路径，以及行为不同的必要错误路径。能用纯函数单元测试覆盖的逻辑不要放入集成测试，因为集成测试依赖录制的 HTTP fixture。
- 用例描述（`tester.test` 的第二个参数）描述被验证的行为，省略实现细节。测试中同样遵守“仅描述当前状态”的注释约定。

## 环境

- 测试不读取本机配置，`akaribot.testing` 会将配置模板部署至临时目录（`AKARI_CONFIG_PATH`）再叠加测试覆盖项。
- 需要非默认配置值时，使用 `mock_config(CoreConfig, 字段=值)` 在进程内覆盖（直接在内存中生效，无需读写配置文件），且字段必须是模板类中已声明的项。
- 集成测试直接调用生产 `parser()`，测试环境由 `MockEnvironment` 预置超级用户身份、启用全部模块并停用 ToS。需要验证平台过滤、模块启用状态或权限判定时，可向 `tester.integrate` 或 `@case` 传入 `platform`、`require_enable`、`superuser` 或 `admin`。HTTP 由 `tests/fixtures/http/` 录制回放。
