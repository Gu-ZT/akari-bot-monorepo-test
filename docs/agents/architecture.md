# 架构

本文说明涉及多个包与文件的结构约束，包括包布局、包发现、导入边界、进程间通信与 CLI 子命令。运行时细节参见 `packages/akari-bot-core/akaribot/core/docs/architecture.md`。

## 包布局

仓库内成员包的目录分布如下：

```text
packages/
  akari-bot-core/        akaribot.core（运行时与公共组件）+ akaribot.modules.core（内置模块）
  akari-bot-s3/          akaribot.s3（S3 兼容对象存储客户端，core 的可选依赖组）
  akari-bot-smtp/        akaribot.smtp（SMTP 邮件发送工具，core 的可选依赖组）
  akari-bot-testing/     akaribot.testing（自研测试框架与运行器）
  akari-bot-cli/         akaribot.cli（实例管理 CLI 与 TUI，独立于 core）
  akari-bot-html2text/   html2text（仓库内的独立副本）
  akari-bot-assets-*/    字体、表情、品牌资产，各自一个成员包
  modules/…              akaribot.modules.<名>，各自一个成员包
  adapters/…             akaribot.adapters.<名>，各自一个成员包
```

## 结构约束

- `akaribot`、`akaribot.modules`、`akaribot.adapters`、`akaribot.assets` 是 PEP 420 命名空间目录，禁止包含 `__init__.py`。`akaribot.core`、`akaribot.s3`、`akaribot.smtp`、`akaribot.testing`、各模块、适配器与资源包是常规包。
- 包发现通过 entry points（`akaribot.modules` / `akaribot.adapters`）完成，目录扫描仅作为备用方案。
- 每个模块、适配器、资源包与工具包在各自的导入包目录下包含 `manifest.toml`，`locales/`、`assets/` 与 `migrations/` 均相对该文件解析。`akaribot.core`、`akaribot.cli` 与独立副本 `html2text` 无需该文件。
- 模块仅导入 `akaribot.core.api` 的公开接口，适配器额外导入 `akaribot.core.api.adapters`。`.agents/scripts/lint_boundaries.py` 的规则 B8 同时检查模块包与适配器包，当代码通过深层路径导入未收录符号时会触发告警。
- `akaribot.core` 内部分离业务服务与通用工具。`akaribot.core.services` 收录依赖内置运行时、数据库或配置模板的领域服务，`akaribot.core.utils` 仅保留底层通用工具模块。
- core 内部出现循环依赖时，在函数内延迟导入或通过专用访问器获取（例如 `akaribot.core.builtins.bot.accessor.get_bot()`）。
- CLI 与 core 之间仅通过子进程通信，入口为 `python -m akaribot.core.entrypoints.{run,registry,config,data,db,peers,modules,docs,rpc}`。
- 各成员包在 `pyproject.toml` 中声明的内部依赖版本约束必须彼此一致。官方模块包之间不得互相依赖。

## CLI 子命令

运行 `.venv/bin/akaribot --help` 或 `.venv/bin/akaribot <子命令> --help` 可查看各子命令用法，完整命令总览参见 `packages/akari-bot-cli/akaribot/cli/docs/commands.md`。

CLI 覆盖实例管理、测试、模块与适配器、配置与数据库、系统服务、虚拟环境、工作区同步、日志读取、脚手架、终端界面、旧版迁移与文档构建等子命令。

`migrate legacy` 命令可将旧版布局的部署迁移至新实例目录。`logs` 命令用于读取实例的日志文件，终端界面日志页复用同一解析规则。
