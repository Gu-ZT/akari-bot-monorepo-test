# 开发流程

本页说明 AkariBot 仓库的环境搭建、测试与静态检查、代码风格以及分支提交规范。整体包划分参见[核心运行时](index.md)。

## 环境准备

仓库采用 uv workspace 结构，根目录 `pyproject.toml` 仅声明工作区成员包与工具配置。首次配置开发环境时，在仓库根目录执行：

```sh
export UV_CACHE_DIR="$PWD/.uvcache"
uv sync --all-extras --dev
```

- 依赖缓存与虚拟环境 `.venv` 均保存在工作区目录内。
- 新增依赖必须通过 `--package` 指定具体成员包，例如 `uv add --package akari-bot-core <包名>`。
- 依赖版本以 `uv.lock` 为准。CI 使用 `--locked --all-extras --dev` 安装，锁文件与依赖声明不一致时安装会直接失败。

## 测试与质量检查

常用命令如下：

| 用途 | 命令 |
| --- | --- |
| 全量测试 | `CI=1 MPLCONFIGDIR=/tmp/mplconfig PYTHONIOENCODING=UTF-8 .venv/bin/python -m akaribot.testing` |
| 单个测试文件 | `.venv/bin/python -m akaribot.testing.run_one packages/akari-bot-core/tests/test_registry.py` |
| 静态与格式检查 | `.venv/bin/ruff check .` 与 `.venv/bin/ruff format --check .` |
| 注释与排版检查 | `.venv/bin/python .agents/scripts/lint_comments.py` |
| 分层与依赖检查 | `.venv/bin/python .agents/scripts/lint_boundaries.py` |
| 内部版本检查 | `.venv/bin/python .agents/scripts/lint_versions.py` |

### 并发测试

`python -m akaribot.testing` 与 `akaribot test` 均支持 `-j` / `--workers <N|auto>`，按 `@func_case` 入口为单位在多个独立工作进程间并行调度：

- **默认策略**：非交互终端或 `CI=1` 且任务数超过 1 时默认启用 `auto`（工作进程数取 CPU 核心数与任务数中的较小值）。交互模式或单任务（例如 `python -m akaribot.testing.run_one`）自动回退至 `1`。
- **手动控制**：传入正整数可指定工作进程数，传入 `-j 1` 可强制单进程串行执行。
- **环境隔离与汇总**：每个工作进程独立隔离实例、配置、缓存与覆盖率目录，结束后按原始收集顺序汇总标准 `junit.xml`。

### 测试基准核对

全量测试完成后，失败用例清单必须与 `.agents/scripts/test_baseline.txt` 按名称一一对应。校验命令：

```sh
.venv/bin/python .agents/scripts/check_test_baseline.py --junit junit.xml --baseline .agents/scripts/test_baseline.txt
```

只读测试使用 `.agents/scripts/test_baseline_readonly.txt`，更新基准时附加 `--update`。

### 提交前检查与 Git 钩子

推送代码前，必须对整个仓库运行上表中的全部 5 项检查（Ruff 静态与格式检查、注释检查、分层检查、内部版本检查）。

通过 `pre-commit install` 安装的本机钩子包含 `uv-export`、`ruff-check --fix`、`ruff-format`，以及附带 `--diff HEAD` 参数的 `comment-lint` 和 `boundary-lint`。本机钩子仅校验本次改动行，不能替代推送前的全仓检查。

## 代码与文档风格

- **格式化**：Ruff 行宽 120、双引号、目标版本 `py312`，忽略 `E402`、`F405`、`F403`、`E741`、`E721`。导入按标准库、第三方库、项目内部分组。
- **分层导入**：模块与适配器仅从 `akaribot.core.api` 或 `akaribot.core.api.adapters` 导入公开接口。核心内部遇到循环依赖时，在函数内延迟导入或通过专用访问器获取。
- **注释**：用于解释设计意图与边界约束，连续行注释不超过 3 行，单条不超过 120 个字符。逻辑清晰的代码省略注释，非公开 API 不添加 docstring。
- **语言与排版**：注释、文档与配置说明统一使用书面中文，中英文之间保留空格，标点采用全角符号。面向用户的文案称呼读者为“你”，机器人自称为“机器人”。
- **描述当前状态**：文档、注释与配置说明仅陈述当前行为与约束，历史演进交由 git 记录。因迁移历史数据保留的兼容逻辑必须写明适用范围。

## 分支与提交规范

- 新功能分支以 `dev/` 为前缀，修复分支以 `fix/` 为前缀，分支名称使用英文。
- 提交信息使用英文书面语，正文附带实际运行的测试结果、失败用例对比或检查输出。
- 移动文件必须使用 `git mv`。根目录保留同名兼容入口导致 git 无法识别重命名时，将改动拆分为 2 次提交，先仅移动文件，再修改内容。
- 修改成员包源码时，必须递增该包 `pyproject.toml` 中的 `version`。CI 在拉取请求（PR）阶段通过 `.agents/scripts/check_versions.py` 校验该规则。无需升级版本时，在提交信息最后一段声明 `Skip-Version: true`（豁免全部包）或 `Skip-Version: <包名>[, <包名>]`（仅豁免指定包）。

## 文档构建工具链

成员包在导入包目录下维护 `docs/` 目录，通过 `docs/config/global/docs.global.toml` 声明标题、简介与排序权重，入口路径注册在 `pyproject.toml` 的 `[project.entry-points."akaribot.docs"]` 节下。

常用管理命令为 `akaribot docs list|build|sync-theme|install-deps|serve|dev|deploy|status|clean`。站点配置位于实例根目录 `docs.toml`，构建产物输出至 `cache/docs/`。

## 相关文档

- 功能模块编写方法，参见[模块开发](module-development.md)。
- 核心公开接口清单，参见[公开 API](public-api.md)。
- 测试框架运行方式，参见[测试框架运行入口](../../../../akari-bot-testing/akaribot/testing/docs/index.md)。
- 包文档元数据字段规范，参见仓库根目录 `docs/package-docs.md`。
