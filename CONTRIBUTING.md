# 贡献指南

感谢你对小可及其衍生项目的关注。

本项目接受各种形式的贡献，各类参与方式与处理流程参见下方[目录](#目录)。参与前请阅读对应章节，以减少维护者的沟通成本。

> [!NOTE]
> 即使暂无代码贡献计划，也可以通过以下方式支持本项目：
> - 为本仓库添加 Star
> - 在自己项目的 README 中引用本项目
> - 将机器人加入群聊或服务器
> - 向他人推荐本项目

## 目录

- [提出问题](#提出问题)
- [参与贡献](#参与贡献)
  - [报告错误](#报告错误)
  - [提出建议](#提出建议)
  - [本地化](#本地化)
- [提交代码更改](#提交代码更改)
  - [快速开始](#快速开始)
  - [开发环境](#开发环境)
    - [依赖冲突与联合求解](#依赖冲突与联合求解)
  - [分支命名](#分支命名)
  - [提交规范](#提交规范)
  - [PR 描述](#pr-描述)
  - [代码风格](#代码风格)
  - [新增模块包](#新增模块包)
- [文字排版](#文字排版)

## 提出问题

> [!NOTE]
> 建议先阅读[《提问的智慧》](https://github.com/ryanhanwu/How-To-Ask-Questions-The-Smart-Way/blob/main/README-zh_CN.md)。
>
> 《提问的智慧》仅介绍通用提问方法，若需要本项目支持，请使用下方联系渠道。

提问前请先搜索是否已有同类 [Issue](https://github.com/Teahouse-Studios/akari-bot/issues)。能在搜索引擎中找到答案的问题，请避免提交 Issue。

需要联系开发者时，可通过以下渠道：

- 在 GitHub 中[提交新 Issue](https://github.com/Teahouse-Studios/akari-bot/issues/new)
- 加入 QQ 平台的[小可公共实例测试群（738829671）](https://qm.qq.com/q/Rmuo5ORYgq)或[茶馆工作室聊天群（979982065）](https://qm.qq.com/q/sjwFNX1NVC)

无论通过何种渠道，都请**详尽描述**问题。

## 参与贡献

### 报告错误

> [!WARNING]
> **严禁**在 Issue 或其他任何公开渠道报告或复现包含敏感信息的安全问题或漏洞。
>
> 涉及敏感内容的问题必须通过电子邮件或私聊联系开发者，参见 [`SECURITY.md`](/SECURITY.md)。
>
> 违反该规则的内容会被删除，由此产生的后果由发布者承担。

提交前请确认是否已有同类 [Issue](https://github.com/Teahouse-Studios/akari-bot/issues)。

若未查询到相关条目，请使用[错误报告模板](https://github.com/Teahouse-Studios/akari-bot/issues/new?template=report_bug.yaml)创建新的 Issue，并提供以下信息：
- 错误的简要描述
- 复现步骤
- 预期结果和实际结果
- 错误信息（若有）

报告应包含上述信息，避免维护者反复追问细节。

### 提出建议

提交前请确认是否已有同类 [Issue](https://github.com/Teahouse-Studios/akari-bot/issues)。

若未查询到相关条目，请使用[功能建议模板](https://github.com/Teahouse-Studios/akari-bot/issues/new?template=feature_request.yaml)创建新的 Issue，并提供以下信息：
- 建议的简要描述
- 可能的实现方案（若有）
- 建议对项目有益的理由（推荐）

已经开发完成的改动，同样建议先提交 Issue 讨论，再创建拉取请求（PR）。

### 本地化

多语言内容由 Weblate 托管，参与翻译或改进文案请前往 [Weblate](https://hosted.weblate.org/engage/akaribot)。

除简体中文外，翻译问题请在 Weblate 中讨论，避免提交至 Issue。

若无 Weblate 账号，可在平台注册。

## 提交代码更改

本节面向准备提交代码的贡献者。本项目对代码改动的限制较少，但下列约定必须遵守。

### 快速开始

1. Fork 本仓库
2. 将 Fork 后的仓库克隆至本机
3. 创建新分支
4. 完成改动
5. 向本项目提交 PR

提交规范参见视频[《🐧你为啥直接 commit 到我的 master 分支啊》](https://bilibili.com/video/BV1pwC6BxEeb)。

### 开发环境

本项目使用 Python，最低版本要求参见 [README](/README.md)。推荐使用 [PyCharm](https://www.jetbrains.com/pycharm) 或 [VS Code](https://code.visualstudio.com)。

本项目使用 [uv](https://docs.astral.sh/uv) 管理依赖。安装依赖：

```sh
uv sync
```

新增依赖：

```sh
uv add <包名>
```

新增依赖必须放入 `pyproject.toml` 中对应的注释分组，并按字母顺序排列。

修改依赖后更新锁文件：

```sh
uv lock
```

### 依赖冲突与联合求解

本项目采用 uv workspace 结构，全部官方成员包共用根目录的 `uv.lock`。生成锁文件时会对全部成员包执行**联合求解**。

若各成员包声明的第三方依赖互不相容（例如对 `packaging` 的版本区间无交集），`uv lock` 会直接失败。报错示例如下：

```sh
  × No solution found when resolving dependencies:
  ╰─▶ Because pkg-a depends on packaging>=24,<25 and pkg-b depends
      on packaging>=25,<26, we can conclude that pkg-a and pkg-b are
      incompatible.
      And because your workspace requires pkg-a and pkg-b, we can conclude
      that your workspace's requirements are unsatisfiable.
```

CI 在 PR 阶段执行 `uv sync --locked`（参见 [`.github/workflows/run-builtin-tester.yml`](/.github/workflows/run-builtin-tester.yml)）。若依赖无解或锁文件过期，该命令会直接失败，从而在 PR 阶段发现第三方依赖冲突。

联合求解仅在单仓库（monorepo）共享锁文件的结构下生效。

该检查存在 2 处边界：

- 联合求解仅覆盖 workspace 内成员包之间的**第三方**依赖互斥，成员包之间的**内部**版本约束另由 `uv run python .agents/scripts/lint_versions.py` 检查：
  - 例如某个成员包声明 `akari-bot-core>=2.0,<3.0`，而 core 当前版本不在该区间内时，`uv lock` 仍会通过，该约束会原样写入发布的 wheel。
- 使用独立 workspace 的包未纳入联合求解，其依赖互斥仅能通过干净环境安装验证发现。

`uv lock` 失败时应调整 `pyproject.toml` 中的约束，使冲突双方的区间重新相容并说明原因。禁止通过 `--no-verify` 绕过检查、手动编辑 `uv.lock` 或放宽约束以规避失败，这类做法仅会将冲突推迟至用户安装阶段显现。

仓库已配置 pre-commit 钩子。安装命令如下：

```sh
pre-commit install
```

安装后，每次提交会自动执行格式化、静态分析与依赖导出。

### 分支命名

新功能与改动分支使用 `dev/` 前缀，缺陷修复分支使用 `fix/` 前缀。分支名称必须使用英文，建议使用简短描述或 Issue 编号。

### 提交规范

提交信息使用英文或简体中文，建议遵循 Conventional Commits 规范。

### PR 描述

提交 PR 时请按模板填写。描述中可以使用 `#<编号>` 关联相关 Issue。

PR 必须通过全部 CI 检查，并获得至少 1 名开发者的同意（Looks Good To Me，LGTM）后才能合并。重大更改必须提交 PR 审查，禁止直接推送至 `master`。

### 代码风格

本项目使用 [Ruff](https://docs.astral.sh/ruff) 完成代码格式化与静态分析。提交前运行以下命令：

```sh
ruff format .
ruff check .
```

VS Code 用户可安装 Ruff 扩展。

### 新增模块包

每个官方模块对应一个独立的 workspace 成员（`packages/modules/akari-bot-module-<名>/`）。新增模块时可使用脚手架生成模板后再按需修改，命令如下：

```sh
akaribot new module <名>          # 交互问答，也可使用 --non-interactive 配合逐项参数
akaribot module add -e .          # 在生成的包目录内执行，脚手架默认启用 --add 并自动执行
```

脚手架生成 `<--dir>/akari-bot-module-<名>/`，与 `packages/modules/akari-bot-module-<名>/` 目录结构一致。基础文件为 `pyproject.toml`、`manifest.toml`、`README.md` 与 `akaribot/modules/<名>/`，可选文件由以下选项控制：

- `--config`：生成 `config.py`，默认停用。
- `--database`：生成 `database/models.py` 与 `migrations/`，默认停用。
- `--assets`：生成 `assets/`，默认停用。
- `--tests`：生成 `tests/test_<名>.py`，默认启用。未勾选 `command` 组件时不生成测试文件。

默认启用 `--add` 选项，生成后会在该目录内自动执行 `akaribot module add -e .`。若需要手动执行，请先进入包目录。

`manifest.toml` 放在导入包目录内，字段与 `akaribot/core/registry.py` 的 `PackageManifest` 一一对应，未使用的字段可整行省略。各字段说明如下：

| 字段 | 用途 |
| --- | --- |
| `schema` | 清单版本，当前为 `1` |
| `requires_core_api` | 兼容的 core 公开 API 区间，当前填写 `">=1,<2"` |
| `locales` / `assets` / `migrations` / `config_migrations` | 各目录相对包根目录的路径，未使用的字段可省略 |
| `config_table` / `config_schema_version` | `config.py` 中 `on_module_config("<名>")` 声明的配置表名与配置版本 |
| `provides_modules` | 该包 `module()` 注册的全部模块名称 |
| `owned_tables` | 该包拥有的数据表，供 `akaribot module remove --purge-data` 使用 |

版本号与依赖清单均来自包元数据（distribution metadata），无需在清单中重复声明。生成后请核对以下约定：

- 代码一律使用 `from akaribot.core.api import ...`，避免引用 `akaribot.core.builtins.*` 这类内部路径。
- 本地化文件**仅提交 `locales/zh_cn.json`**，其余语言交由 Weblate 自动提交。键名前缀必须与模块名称一致。
- 对 `akari-bot-core` 的依赖版本约束必须与仓库中其余官方成员包**完全一致**（具体区间参见现有官方成员包的 `pyproject.toml`），由 `uv run python .agents/scripts/lint_versions.py` 检查。
- 官方模块包之间**不得存在相互依赖**（对应 `.agents/scripts/lint_boundaries.py` 的规则 B10）。
- 若模块需要创建数据表，迁移文件应放在 `migrations/` 中并保证可重复执行。某条迁移记录（revision）是否已应用，仅通过查询 `schema_migrations` 数据表判断。
- 包内不得包含 `akaribot/__init__.py`，因为 `akaribot` 是命名空间包（对应规则 B7）。

提交前依次运行以下检查：

```sh
uv run ruff check . && uv run ruff format --check .
uv run python .agents/scripts/lint_comments.py      # 检查注释书面语与块长
uv run python .agents/scripts/lint_boundaries.py    # 检查分层边界、命名空间与依赖声明
uv run python .agents/scripts/lint_versions.py      # 检查内部版本约束一致性
```

## 文字排版

> “有研究显示，打字的时候不喜欢在中文和英文之间加空格的人，感情路都走得很辛苦，有七成的比例会在 34 岁的时候跟自己不爱的人结婚，而其余三成的人最后只能把遗产留给自己的猫。毕竟爱情跟书写都需要适时地留白。
>
> 与大家共勉之。”
>
> ——[vinta/paranoid-auto-spacing](https://github.com/vinta/pangu.js)

本项目的所有中文文字排版（包括本文）参考[中文文案排版指北](https://github.com/sparanoid/chinese-copywriting-guidelines/blob/master/README.zh-Hans.md)。

规则包括：
- 中英文之间需要增加空格
- 使用全角中文标点
- 专有名词使用正确的大小写

以下情况例外：
- 简体中文使用弯引号
- 链接前后不额外增加空格

补充约定：
- 称呼用户统一使用“你”
- 机器人自称时避免使用“我”，统一使用“机器人”
- 避免使用第一人称描述
- 机器人的第三人称统一为“它”

---

# Contributing Guide

Thank you for your interest in AkariBot (and its derivative projects)!

We welcome contributions of all kinds. For detailed information on different ways to participate and the corresponding workflows, please refer to the [table of contents](#table-of-contents) below.

Before starting to contribute, please make sure to read the relevant sections. This will significantly reduce the burden on maintainers and lead to a smoother collaboration experience for everyone.

> [!NOTE]
> If you like this project but are not planning to contribute code at the moment, that's completely fine. You can still support us in the following ways:
> - Star this repository
> - Mention / link to this project in your own project's README
> - Add the bot to your group chat / server
> - Share or recommend the project / bot to others

## Table of Contents

- [Asking Questions](#asking-questions)
- [Making Contributions](#making-contributions)
  - [Reporting Bugs](#reporting-bugs)
  - [Suggesting Features](#suggesting-features)
  - [Localization](#localization)
- [Submitting Code Changes](#submitting-code-changes)
  - [Quick Start](#quick-start)
  - [Development Environment](#development-environment)
  - [Branch Naming](#branch-naming)
  - [Commit Message Convention](#commit-message-convention)
  - [Pull Request Description](#pull-request-description)
  - [Code Style](#code-style)
  - [Adding a Module Package](#adding-a-module-package)
- [Text Typography (for Chinese)](#text-typography-for-chinese)

## Asking Questions

> [!NOTE]
> We strongly recommend reading [*How To Ask Questions The Smart Way*](http://www.catb.org/~esr/faqs/smart-questions.html) first — it helps avoid unnecessary back-and-forth.
>
> Notice: This guide is not a help desk for this project!

Before asking, please search whether a similar [issue](https://github.com/Teahouse-Studios/akari-bot/issues) already exists. For very obvious questions, we recommend trying a search engine first.

If you still need to reach the developers, you can use these channels:

- Create a new [issue](https://github.com/Teahouse-Studios/akari-bot/issues/new)
- Join the QQ group for [public instance testing (738829671)](https://qm.qq.com/q/Rmuo5ORYgq) or the [Teahouse Studios chat group (979982065)](https://qm.qq.com/q/sjwFNX1NVC)
- We are not online on Discord frequently, so there is no Discord server at present.

No matter which method you choose, please **describe your problem in as much detail as possible**.

## Making Contributions

### Reporting Bugs

> [!WARNING]
> **Never** report or reproduce security issues / vulnerabilities that involve sensitive information in Issues or any public channels.
>
> Such issues must be reported privately via email or direct message to the developers. See [`SECURITY.md`](/SECURITY.md).
>
> Content that violates this rule will be removed. Persistent violation may have consequences.

Before submitting a bug report, please check if a similar [issue](https://github.com/Teahouse-Studios/akari-bot/issues) already exists.

If not, create a new Issue using the [Bug Report template](https://github.com/Teahouse-Studios/akari-bot/issues/new?template=report_bug.yaml) and include:

- A short description of the bug
- Steps to reproduce
- Expected vs. actual behavior
- Error messages / logs (if any)

A good bug report should not require others to keep asking for more details. Please provide as much complete information as possible.

### Suggesting Features

Before suggesting a feature, please check if a similar [issue](https://github.com/Teahouse-Studios/akari-bot/issues) already exists.

If not, create a new issue using the [Feature Request template](https://github.com/Teahouse-Studios/akari-bot/issues/new?template=feature_request.yaml) and include:

- A short description of the suggestion
- Possible implementation ideas (optional but welcome)
- Why this would benefit the project (recommended)

Even if you have already implemented the feature, we still recommend opening an Issue for discussion first before submitting a pull request — it helps ensure alignment.

### Localization

Internationalization content for this project is hosted on Weblate. You can participate in translation and improvement [here](https://hosted.weblate.org/engage/akaribot).

To avoid unnecessary issues clutter, we prefer that translation-related discussions (except for Simplified Chinese) happen on Weblate rather than in issues.

If you do not have a Weblate account, feel free to contact the developers and we can submit the translations on your behalf.

## Submitting Code Changes

This section covers code contributions. The project does not impose many restrictions on code changes, but the
conventions below are required.

### Quick Start

1. Fork the repository
2. Clone your fork locally
3. Create a new branch
4. Make your changes
5. Open a pull request to this repository

Never commit directly to another repository's `master` / `main` branch.

### Development Environment

The project is based on Python. Make sure you meet the minimum Python version requirement (see [README](/README.md)).

Recommended IDEs: [PyCharm](https://www.jetbrains.com/pycharm) or [VS Code](https://code.visualstudio.com).

This project uses [uv](https://docs.astral.sh/uv) to manage dependencies. After installing uv, run:

```bash
uv sync
```

To add a new dependency:

```bash
uv add <package-name>
```

Please move the new dependency to the appropriate commented group in `pyproject.toml` and sort dependencies alphabetically.

Finally, remember to lock the dependencies:

```bash
uv lock
```

Pre-commit hooks are already configured. Install them with:

```bash
pre-commit install
```

They will automatically run formatting, linting, dependency export, etc. on commit.

### Branch Naming

Branches for new features or changes use the `dev/` prefix; bugfix branches use the `fix/` prefix.

Branch names must be in English. Short descriptive names or Issue numbers (e.g. `dev/add-xxx-command`, `fix/123`) are recommended.

### Commit Message Convention

Commit messages should be written in English or Simplified Chinese. No other strict requirements.

Following [Conventional Commits](https://www.conventionalcommits.org/) is appreciated but not mandatory.

### Pull Request Description

Pull request titles refer to the [commit message](#commit-message-convention). The body text according to the template.

It is recommended to [reference related issues](#suggesting-features) in the description by writing `#<number>`.

A pull request must pass all CI checks and receive at least 1 developer's LGTM (Looks Good To Me) before it can be merged.

Major changes should not be pushed directly to `master` — please open a pull request for review.

### Code Style

This project uses [Ruff](https://docs.astral.sh/ruff) for formatting and static analysis. Before submitting code, please run:

```bash
ruff format .
ruff check .
```

If you're using VS Code, installing the Ruff extension is recommended.

### Adding a Module Package

The repository is split into packages, and every official module is its own workspace member
(`packages/modules/akari-bot-module-<name>/`). Generate a new module with the scaffold, then adapt it:

```bash
akaribot new module <name>        # interactive questionnaire; --non-interactive plus per-item options for scripts
akaribot module add -e .          # run inside the generated package; the scaffold's --add already does this
```

The scaffold writes `<--dir>/akari-bot-module-<name>/`, mirroring `packages/modules/akari-bot-module-<name>/`:
`pyproject.toml`, `manifest.toml`, `README.md`, `akaribot/modules/<name>/` (with `config.py`,
`database/models.py`, `migrations/`, `locales/zh_cn.json`, `assets/`) and `tests/test_<name>.py`.

`manifest.toml` lives inside the import package. Its fields map one-to-one to `PackageManifest` in
`akaribot/core/registry.py`, and capabilities that are not used are omitted entirely:

| Field | Purpose |
| --- | --- |
| `schema` | Manifest version, currently `1` |
| `requires_core_api` | Compatible core public API range, currently `">=1,<2"` |
| `locales` / `assets` / `migrations` / `config_migrations` | Directory paths relative to the package root; omitted when absent |
| `config_table` / `config_schema_version` | Table registered by `on_module_config("<name>")` in `config.py`, and its config version |
| `provides_modules` | Every module name registered by `module()` in this package |
| `owned_tables` | Database tables owned by this package, used by `akaribot module remove --purge-data` |

The manifest deliberately carries **no version and no dependency list**: distribution metadata is the single
source of truth for both. After generating, check the hard requirements:

- Import from the facade only: `from akaribot.core.api import ...`, never deep paths such as `akaribot.core.builtins.*`.
- Only `locales/zh_cn.json` is committed; other languages come from Weblate. Locale keys are prefixed with the module name.
- Declare the core constraint as `akari-bot-core>=0.1.0,<1.0`. This string must be **byte-for-byte identical**
  across all first-party packages; `python .agents/scripts/lint_versions.py` checks it.
- Official module packages must not depend on each other (`.agents/scripts/lint_boundaries.py`, rule B10).
- Database migrations live in `migrations/` and must be repeatable; whether a revision has been applied is
  decided solely by the `schema_migrations` table.
- Never add `akaribot/__init__.py`: `akaribot` is a namespace package (rule B7).

Run all gates before committing:

```bash
uv run ruff check . && uv run ruff format --check .
uv run python .agents/scripts/lint_comments.py      # comment style and block length
uv run python .agents/scripts/lint_boundaries.py    # layering, namespaces, dependency declarations
uv run python .agents/scripts/lint_versions.py      # internal version constraint consistency
```

## Text Typography (for Chinese)

> “Research shows that, people adding no space between Chinese and English suffer from pathetic relationships. 70% of them are married by the age of 34, with someone they don't love; 30% of them left everything for their cats and died. Blank spaces are essential to both romance and writing.”
>
> —— [vinta/paranoid-auto-spacing](https://github.com/vinta/pangu.js)

All Chinese text in this project (including this document) follows the guidelines from [*Chinese Copywriting Guidelines*](https://github.com/sparanoid/chinese-copywriting-guidelines/blob/master/README.en.md).

Includes (but is not limited to):

- Place one space before/after English words
- Use punctuation in fullwidth form
- Avoid jargons

Exceptions:

- Use curly quotation marks instead of  corner brackets for Chinese Simplified
- No extra spaces before/after links

Additional project-specific conventions:

- Address users with “你” (informal/casual “you”) and avoid the polite variant
- When the bot refers to itself, avoid “我” (I / me); use “机器人” (the Bot / this Bot) instead
- Avoid first-person descriptions whenever possible
- The bot's third-person pronoun is uniformly “它” (it / it)
