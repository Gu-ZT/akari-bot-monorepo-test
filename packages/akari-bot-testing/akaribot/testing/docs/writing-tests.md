# 编写用例

本文介绍测试用例的目录约定、装饰器写法、常用匹配器与测试环境差异。`@func_case` 适用于独立测试文件中的集成测试，`@case` 适用于直接在命令定义上方声明的轻量级用例。运行器与 pytest 插件的差异参见[测试框架](index.md)。

## 文件位置

| 目录 | 内容 |
| --- | --- |
| `tests/unit/` | 纯函数与类型测试，由 pytest 收集 |
| `tests/integration/` | 覆盖完整命令执行流程的集成测试 |
| `tests/fixtures/http/` | 录制的 HTTP 响应 |
| `tests/fixtures/webrender/` | 录制的 WebRender 源码 |
| `tests/helpers/` | RPC 节点等辅助进程 |
| `packages/*/tests/` | 包内置的测试 |

文件名称以 `test_` 开头。不同包可以存在同名文件，运行器按仓库相对路径生成模块名称。

## `@func_case`

由 `@func_case` 标记的 async 函数为一个测试用例，其参数为 `Tester`。用例通常在末尾执行 `return tester`，框架也会从传入对象中收集测试结果。在 pytest 前端下，任一子测试失败时，该 pytest 用例直接判定为失败。

示例：

```python
from akaribot.testing import Contains, Tester, func_case


@func_case
async def test_version(tester: Tester):
    await tester.integrate("~version", Contains("版本"), "version 应输出版本信息")
    return tester
```

`Tester` 提供两个检查方法：

- `await tester.integrate(input_, expected=None, note=None, timeout=None)`：发送一条命令并校验输出。`input_` 为字符串列表时表示连续多条消息，用于交互式命令。
- `await tester.test(func, note=None)`：调用纯函数或布尔判断函数，返回 `True` 即通过，支持同步与异步函数。

`Tester` 还提供 `mock_config(ConfigCls, 字段=值)`，返回上下文管理器，用于在进程内覆盖配置项。

`expected` 参数接收 `Expectation` 实例。在自研运行器中传入 `None` 表示需要人工复核，在 CI 模式下该子测试会转为 SKIP。pytest 前端将 `expected=None` 的子测试直接判定为通过。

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

- 第一个参数为输入内容，第二个参数为期望值，此外可指定 `note` 与 `timeout`。
- 由 `@case` 注册的用例按注册顺序串行执行。

## 匹配器

全部匹配器继承 `Expectation`，可用 `&`、`|`、`~` 组合，也可直接用 `All`、`Any`、`Not`。

| 匹配器 | 判定 |
| --- | --- |
| `Match(text)` | 渲染后的文本精确相等，默认不区分大小写 |
| `Equal(message)` | 可发送消息链完全相等 |
| `Contains` / `ContainsAll` / `ContainsAny` | 包含一个 / 全部 / 任一字符串 |
| `StartsWith` / `EndsWith` / `Regex` | 前缀、后缀、正则 |
| `InOrder` / `StructureEqual` | 元素按指定类型的顺序出现 / 数量、顺序与类型严格一致 |
| `Length` / `Count` / `OutputCount` | 元素总数 / 指定类型元素数量 / 平台操作条目数 |
| `Exist` | 存在指定类型的元素 |
| `Empty` / `AnyOutput` | 无输出 / 有输出 |
| `Raise` / `NoException` | 期望异常 / 期望不抛出异常 |
| `ActionContains` | 平台操作包含指定内容 |
| `Predicate(func)` | 自定义判定函数 |

`Contains` 同时检查纯文本与带媒体描述的完整文本。`ActionContains` 用于撤回、禁止发言等平台操作。

## 测试环境

集成测试使用 `akaribot/testing/mock/parser.py` 的简化解析器，与生产解析器存在三点差异：

1. 不按平台过滤模块。
2. 命令分发不检查模块是否处于启用状态，无需先执行 `~module enable`。
3. 发送者默认具有超级用户身份，多数权限检查直接通过。

因此测试通过并不代表命令在真实平台上可以正常触发。涉及平台过滤、模块启用状态与权限判定的修改需要另行验证。

测试环境还提供以下模拟组件：

- `mock/database.py`：内存 SQLite，运行用例前重新构建。
- `mock/loader.py`：加载全部已发现模块，支持动态替换属性（monkey patch）。
- `mock/config.py`：`mock_config()` 在进程内覆盖配置项。
- `mock/random.py`：固定种子，随机输出可复现。
- `mock/scheduler.py`：计划任务的列表查询与手动执行。
- `mock/http.py` 与 `mock/fixtures.py`：按 URL、方法、请求体摘要回放 HTTP 响应。
- `mock/webrender.py`：按 URL 回放 WebRender 源码与占位截图。
- `mock/session.py`：记录 `sent`、`action` 与按钮数据。

需要替换 `Config` 等全局对象时，请使用 `unittest.mock.patch`。

## Fixture

`load_modules()` 默认加载 `tests/fixtures/http/` 与 `tests/fixtures/webrender/` 下的录制数据，未录制的请求不会访问真实网络。

新增网络模块用例时，请使用以下工具录制数据：

- HTTP 响应使用 `tests/capture_http_fixtures.py` 录制，手动构造时可调用 `save_fixture()`。
- WebRender 数据使用 `tests/capture_webrender_fixtures.py` 录制。

设置 `AKARI_TEST_ALLOW_LIVE_HTTP=1` 时放行未录制的请求。

HTTP 录制数据的文件名根据 URL、请求方法与请求体摘要计算哈希值生成。同一 URL 的不同请求体分别保存为独立文件。

## 常见陷阱

- 自动化运行必须设置 `CI=1`，未设置时人工复核与交互输入会在非交互终端中阻塞。
- `tests/unit/` 中的 `@func_case` 用例由 pytest 收集。子测试失败时，该 pytest 用例直接判定为失败。
- pytest 前端的单个用例超时通过 `@pytest.mark.akari_timeout` 或 `AKARI_TEST_TIMEOUT` 调整。
- `tests/run_one.py` 强制 CI 模式，不适用于需要人工复核的用例。结束时调用的 `os._exit` 会跳过常规清理。
- 仅检查对外行为，不要检查私有属性、调用次数、日志条数或提示文案的完整措辞。
- 比较结构化返回值时优先声明必需字段，避免因新增字段导致既有用例失败。
- 集成用例会启动队列轮询与后台任务。用例结束前确保会话正常关闭，避免残留未完成的后台任务。
- Windows 下运行中文测试时设置 `PYTHONIOENCODING=UTF-8`。
- 请勿在本地运行全量测试。全量测试在 CI 中执行，本地开发仅需运行与改动相关的测试文件或测试函数。
