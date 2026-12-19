# 编写用例

本文介绍测试用例的目录约定、装饰器写法、常用匹配器与测试环境差异。运行器与 pytest 插件的差异参见[测试框架](index.md)。

`@func_case` 适用于独立测试文件中的集成测试，`@case` 适用于直接在命令定义上方声明的命令内联用例。

## 文件位置

| 目录 | 内容 |
| --- | --- |
| `packages/<包名>/tests/` | 核心、CLI、测试框架与平台适配器包的单元及集成测试 |
| `packages/<分类>/<包名>/tests/` | 模块、资源等分类包的单元及集成测试 |
| `packages/<分类>/<包名>/tests/fixtures/http/` | 录制的 HTTP 响应，由 `load_http_fixtures()` 自动发现 |
| `packages/<分类>/<包名>/tests/fixtures/webrender/` | 录制的 WebRender 源码，由 `load_webrender_fixtures()` 自动发现 |
| `packages/akari-bot-core/tests/helpers/` | RPC 节点等辅助进程 |
| `.agents/scripts/tests/`、`.github/scripts/tests/`、`tools/tests/` | 仓库级脚本测试，由 pytest 收集 |

文件名以 `test_` 开头。不同包可以存在同名文件，运行器按仓库相对路径生成模块名称。

## `@func_case`

由 `@func_case` 标记的异步函数为一个测试用例，其参数为 `Tester`。用例通常在末尾返回 `tester`，框架也会从传入对象中收集测试结果。在 pytest 前端下，任一子测试失败时，该 pytest 用例直接判定为失败。

示例：

```python
from akaribot.testing import HasI18N, Tester, func_case


@func_case
async def test_version(tester: Tester):
    await tester.integrate(
        "~version",
        HasI18N("core.message.about.version") | HasI18N("core.message.about.version.unknown"),
        "version 应输出版本信息",
    )
    return tester
```

`Tester` 提供 2 个检查方法：

- `await tester.integrate(input_, expected=None, note=None, timeout=None, *, platform=None, require_enable=False, superuser=True, admin=True)`：发送一条命令并校验输出。`input_` 为字符串列表时表示连续多条消息，用于交互式命令。关键字参数用于覆盖会话平台、模块启用检查与权限身份。
- `await tester.test(func, note=None)`：调用纯函数或布尔判断函数，返回 `True` 即通过，支持同步与异步函数。

`Tester` 还提供 `mock_config(ConfigCls, 字段=值)`，返回上下文管理器，用于在进程内覆盖配置项。

`expected` 参数接收 `Expectation` 实例。在自研运行器中传入 `None` 表示需要人工复核，在 CI 模式下该子测试会标记为 SKIP。pytest 前端将 `expected=None` 的子测试直接判定为通过。

## `@case`

`@case` 直接声明在命令定义上方，模块导入时自动注册该用例。

示例：

```python
from akaribot.testing import Match, case


@case("~test say Hello", Match("Hello is Hello"))
@test.command("say <word>")
async def _(msg: Bot.MessageSession, word: str):
    await msg.finish(f"{word} is {msg.parsed_msg['<word>']}")
```

说明：

- 第一个参数为输入内容，第二个参数为期望值，此外可指定 `note`、`timeout` 以及与 `tester.integrate()` 同名的环境关键字参数（`platform`、`require_enable`、`superuser`、`admin`）。
- 由 `@case` 注册的用例按注册顺序串行执行。

## 匹配器

全部匹配器继承 `Expectation`，可以使用 `&`、`|`、`~` 组合，也可以直接使用 `All`、`Any`、`Not`。

| 匹配器 | 判定 |
| --- | --- |
| `Match(text)` | 渲染后的文本精确相等，默认不区分大小写 |
| `Equal(message)` | 可发送消息链完全相等 |
| `Contains` / `ContainsAll` / `ContainsAny` | 包含指定 / 全部 / 任一字符串 |
| `StartsWith` / `EndsWith` / `Regex` | 前缀、后缀、正则 |
| `InOrder` / `StructureEqual` | 元素按指定类型的顺序出现 / 数量、顺序与类型严格一致 |
| `Length` / `Count` / `OutputCount` | 元素总数 / 指定类型元素数量 / 平台操作条目数 |
| `Exist` | 存在指定类型的元素 |
| `Empty` / `AnyOutput` | 无输出 / 有输出 |
| `Raise` / `NoException` | 期望异常 / 期望不抛出异常 |
| `ActionContains` | 平台操作包含指定内容 |
| `HasI18N(key, **params)` | 包含指定本地化键名及对应插值参数 |
| `Predicate(func)` | 自定义判定函数 |

`Contains` 同时检查纯文本与带媒体描述的完整文本。`ActionContains` 用于撤回、禁止发言等平台操作。

`HasI18N(key, **params)` 用于校验本地化文案键名与插值参数，按以下规则判定：

- **捕获与参数匹配**：在 `as_sendable()` 渲染前捕获 `I18NContext` 与内嵌的 `{I18N:...}` 记录。支持按 `params` 子集匹配，参数值可传入具体值、`Expectation` 或布尔判断函数。
- **渲染回退**：对于直接调用 `session.locale.t(...)` 的命令，当 `params` 提供了模板声明的全部占位符取值时，匹配器会自动改用当前 `session_info` 渲染文案并匹配输出文本。
- **键名与完整性校验**：语言文件中不存在指定键名时直接抛出 `KeyError`，防止拼写错误或已删除的键在 `Not(HasI18N(...))` 中误判定为通过。输出中残留未展开的 `{I18N:...}`、`${...}` 或 `{TERM:...}` 标记时判定为失败。

## 测试环境

集成测试直接调用生产解析器 `akaribot/core/builtins/parser/message.py` 中的 `parser()`，会话对象由 `akaribot/testing/mock/session.py` 的 `MockMessageSession` 提供。`run_test_case()` 在消息进入解析器前准备好默认测试状态：

- 为测试发送者设置超级用户标记。
- 在测试场景中一次性启用全部模块，使 <CommandInline command="coin" /> 等命令可以直接发送。
- 通过测试配置停用服务条款（ToS），防止连续命令触发频率限制。

需要验证平台过滤、模块启用状态或权限判定时，可以为 `tester.integrate()` 或 `@case` 传入下列关键字参数（省略时保持默认行为）：

| 参数 | 作用 |
| --- | --- |
| `platform="QQ\|Group"` | 将会话切换为指定场景前缀（`client_name` 提取首段），按 `available_for` 与 `exclude_from` 过滤模块 |
| `require_enable=True` | 按场景实际的模块启用状态判定，未启用时进入生产环境的启用确认流程 |
| `superuser=False` | 发送者为非超级用户身份，受限命令按生产提示拒绝执行 |
| `admin=False` | 场景管理员判定返回 `False`，`required_admin` 命令被拒绝执行 |

示例：

```python
await tester.integrate(
    ["~coin", "是"],
    HasI18N("parser.module.disabled.prompt", module="coin") & HasI18N("coin.message.single.prompt"),
    require_enable=True,
)
await tester.integrate(
    "~wiki-audit query ...",
    HasI18N("parser.superuser.permission.denied"),
    superuser=False,
)
```

每次调用 `tester.integrate()` 前，测试框架都会清除解析器的重复匹配指纹缓存，确保连续发送相同格式的正则消息都能独立触发。用例本身仍应仅校验对外可观察行为，避免依赖这些内部实现细节。

测试环境还提供以下模拟组件：

- `mock/environment.py`：`MockEnvironment` 定义会话的场景前缀、启用检查与权限身份。
- `mock/database.py`：内存 SQLite，运行用例前重新构建。
- `mock/loader.py`：加载全部已发现模块，支持动态替换属性（monkey patch）。
- `mock/config.py`：`mock_config()` 通过配置来源接口在进程内覆盖配置项。
- `mock/random.py`：固定种子，随机输出可复现。
- `mock/scheduler.py`：计划任务的列表查询与手动执行。
- `mock/http.py` 与 `mock/fixtures.py`：按 URL、方法、请求体摘要回放 HTTP 响应。
- `mock/webrender.py`：按 URL 回放 WebRender 源码与占位截图。
- `mock/session.py`：记录 `sent`、`action` 与按钮数据，并按 `MockEnvironment` 判定原生管理权限。

需要替换 `Config` 等全局对象时，请使用 `unittest.mock.patch`。

## Fixture

`load_modules()` 默认调用 `load_http_fixtures()` 与 `load_webrender_fixtures()`，自动发现并加载各包 `tests/fixtures/http/` 与 `tests/fixtures/webrender/` 下的录制数据，同时默认拦截未录制的网络请求。

新增网络模块用例或合成数据时，请使用以下工具录制或构造数据：

- HTTP 响应使用 `tools/capture_http_fixtures.py` 录制，手动构造时可调用 `save_fixture()`。
- WebRender 数据使用 `tools/capture_webrender_fixtures.py` 录制。
- 定时任务的 HTTP 与 WebRender Fixture 使用 `tools/capture_schedule_fixtures.py` 捕获。
- 无法录制的合成 Fixture 使用 `tools/build_synthetic_fixtures.py` 构造。

设置 `AKARI_TEST_ALLOW_LIVE_HTTP=1` 时放行未录制的请求。

HTTP 录制数据的文件名根据 URL、请求方法与请求体摘要计算哈希值生成。同一 URL 的不同请求体分别保存为独立文件。

## 常见陷阱

- 自动化运行必须设置 `CI=1`，未设置时人工复核与交互输入会在非交互终端中阻塞。
- 包内 `@func_case` 用例也可由 pytest 收集。子测试失败时，该 pytest 用例直接判定为失败。
- pytest 前端的单个用例超时通过 `@pytest.mark.akari_timeout` 或 `AKARI_TEST_TIMEOUT` 调整。
- `python -m akaribot.testing.run_one` 强制启用 CI 模式，仅适用于自动化验证用例。结束时调用的 `os._exit` 会跳过常规清理。
- 仅检查对外行为，避免依赖私有属性、调用次数、日志条数或提示文案的完整措辞。校验固定提示、状态消息或错误分支时，优先使用 `HasI18N` 匹配本地化键名与关键参数。
- 比较结构化返回值时优先声明必需字段，避免因新增字段导致既有用例失败。
- 集成用例会启动队列轮询与后台任务。用例结束前确保会话正常关闭，避免残留未完成的后台任务。
- 在 Windows 下运行中文测试时，请设置 `PYTHONIOENCODING=UTF-8`。
- 请勿在本机运行全量测试。全量测试在 CI 中运行，本机开发仅需运行与改动相关的测试文件或测试函数。
