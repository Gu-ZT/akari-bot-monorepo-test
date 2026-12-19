# 测试

测试本身也有维护成本，冗余用例会延长 CI 运行时间并掩盖真实失败。新增测试前确认删掉它会遗漏哪个真实缺陷，说不清楚就无需编写。框架细节参见 `packages/akari-bot-testing/akaribot/testing/docs/index.md` 与 `packages/akari-bot-testing/akaribot/testing/docs/writing-tests.md`。

## 运行

- **用例位置与入口**：仓库级脚本测试位于 `.agents/scripts/tests/`、`.github/scripts/tests/` 与 `tools/tests/`，运行命令为 `.venv/bin/python -m pytest .agents/scripts/tests .github/scripts/tests tools/tests`。包内用例位于 `packages/<包名>/tests/` 与 `packages/<分类>/<包名>/tests/`，通过 `.venv/bin/python -m pytest packages/<包名>/tests` 或 `akaribot.testing` 运行。根目录 `tester.py` 是 `akaribot.testing` 的兼容入口。
- **本机范围**：仅运行改动相关的入口（`.venv/bin/python -m akaribot.testing.run_one <包内用例路径> [入口名称]`），全量测试留给 CI 执行。
- **`CI=1`**：必须设置 `CI=1`，否则运行器中无 `Expectation` 的用例会调用 `input()` 等待人工复核。设置后这类用例转为 SKIP，全量测试结束后输出 `junit.xml`。
- **并发控制**：`python -m akaribot.testing` 与 `akaribot test` 均支持 `-j / --workers <N|auto>`。非交互模式或 `CI=1` 且待执行入口多于 1 个时默认启用 `auto`，交互模式或单入口回退至 `1`，传入 `-j 1` 可强制单进程串行。
- **超时与重置**：pytest 前端的单个用例超时通过 `@pytest.mark.akari_timeout` 或 `AKARI_TEST_TIMEOUT` 调整。中途需要重建内存数据库与模块注册表时请求 `fresh_db` fixture。
- **失败基准**：全量测试的失败清单必须与 `.agents/scripts/test_baseline.txt` 按名称一一对应（通过 `.agents/scripts/check_test_baseline.py` 对比）。只读测试使用独立基准 `.agents/scripts/test_baseline_readonly.txt`。
- **CI 分片**：`.github/scripts/test_shard.py` 按加权最长耗时优先（LPT）策略拆分并行分片，支持传入 `--junit` 复用历史耗时。各分片 JUnit 报告合并后与同一基准对比，不受分片数量影响。
- **等待方式**：避免固定 `sleep` 等待，超时等待改用 `akaribot.testing.timing.TIME_SCALE`。

## 编写

### 选型与复用

- **先搜索再编写**：用 `grep` 查清现有测试是否已覆盖同一行为。已覆盖则扩展原用例，避免新建。
- **同步清理**：修改行为时替换旧测试，避免新旧并存。删除功能时同步删除对应测试与 `tests/fixtures/` 中未被引用的 fixture。
- **跳过无效测试**：构造器与默认值、常量、getter/setter、标准库或第三方库的直接转发，以及仅验证无异常的基本检查用例，均可省略。
- **合并变体**：同一行为仅写 1 个用例，不同输入变体通过参数表或遍历覆盖，避免逐个注册 `tester.test`。
- **避免对称重复**：代码路径相同的对称场景（例如发送方与目标方、群聊与私聊，或在各平台重复验证“缺失媒体被跳过”）仅测其一。存在分支差异时才分别覆盖。
- **缺陷回归**：仅在现有测试未覆盖该场景时补回归用例，放入该功能原有的测试文件中。
- **保留关键路径**：安全与权限判定、数据迁移与一致性、并发与锁，以及每个功能的主路径必须保留，不得为精简而删除。

### 断言与覆盖

- **仅测可观察行为**：检查返回值、发出的消息、持久化结果、权限与安全判定，避免断言模拟对象调用次数、私有属性、私有函数或日志原文。
- **按内容分层选用匹配器**：
  - 输出含动态数据、媒体元素或平台操作时，校验动态取值、标识或消息结构（例如 `Contains`、`ContainsAll`、`Exist`、`ActionContains`），不依赖周围的中文提示文案。
  - 输出为固定提示、状态消息、错误分支或权限拒绝时，用 `HasI18N("key", **参数)` 校验本地化键名与关键参数。
  - 仅在本地化或格式化测试（例如 `test_i18n.py` 与 `test_term_locale.py`）中直接校验渲染后的中文文案。
- **注册要求**：每个 `_test_` 函数必须由 `tester.test` 注册，未注册的函数属于无效代码。
- **集成与单元分工**：集成测试为每条命令仅保留 1 条主路径与行为不同的必要错误路径。因集成测试依赖录制的 HTTP fixture，纯函数逻辑优先写成单元测试。

### 文件与组织

- **按主题归档**：每个功能（模块、适配器或子系统）对应 1 个测试文件，新增用例追加至原文件，避免新建 `test_more_*`、`test_*_more`、`test_*_fixes` 等零散文件。
- **目录归属**：
  - 包内单元与集成用例位于 `packages/<包名>/tests/` 与 `packages/<分类>/<包名>/tests/`。
  - 包级 HTTP 与 WebRender fixture 位于 `packages/<分类>/<包名>/tests/fixtures/{http,webrender}/`。
  - RPC 辅助进程位于 `packages/akari-bot-core/tests/helpers/`。
  - 仓库级脚本测试位于 `.agents/scripts/tests/`、`.github/scripts/tests/` 与 `tools/tests/`。
- **描述写法**：`tester.test` 第二个参数直接说明被验证的行为，省略实现细节，同样遵守“仅描述当前状态”的约定。

## 环境

- **配置隔离**：`akaribot.testing` 会将配置模板部署至临时目录（`AKARI_CONFIG_PATH`）并叠加测试覆盖项。
- **内存覆盖**：需要非默认配置值时，使用 `mock_config(CoreConfig, 字段=值)` 在进程内生效，无需读写配置文件。字段必须在模板类中已声明。
- **集成环境**：直接调用生产 `parser()`。`MockEnvironment` 预置超级用户身份、启用全部模块并停用服务条款（ToS）。HTTP 请求由 `load_http_fixtures()` 从 `packages/<分类>/<包名>/tests/fixtures/http/` 自动发现并回放。
- **权限与平台覆盖**：验证平台过滤、模块启用状态或权限判定时，向 `tester.integrate` 或 `@case` 传入 `platform`、`require_enable`、`superuser` 或 `admin`。
