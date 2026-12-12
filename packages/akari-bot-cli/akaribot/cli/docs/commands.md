# 命令参考

本页收录 `akaribot` 全部子命令的参数、行为与环境变量，适合编写自动化脚本、CI 流水线或无界面服务器运维时查阅。

日常交互式操作可直接使用[终端界面](tui.md)，首次部署参见[自搭建指南](self-hosting.md)。

## 全局约定

全局选项必须置于子命令之前：

```sh
akaribot --lang en_us init ./bot
akaribot --version
```

- **界面语言**：`--lang zh_cn|en_us` 仅影响本次调用的提示文案，不修改实例默认语言。置于子命令之后会被视为未知选项。
- **实例定位**：需要实例的命令均接受 `--instance` / `-I`。解析顺序依次为显式路径、`AKARI_INSTANCE_DIR` 与向上逐级查找 `akaribot.toml`。
- **机器可读输出**：`--json` 通常在 stdout 输出单行 JSON，`docs dev` / `docs serve` 输出逐行事件。进度与警告一律写入 stderr。
- **安全与预演**：删除类写入支持 `--yes` / `-y` 跳过确认，`--dry-run` 仅输出计划而不写入文件或调用安装器。

## 子命令导航

| 分组 | 子命令 |
| --- | --- |
| 实例与运行 | [`init`](#init)、[`run`](#run)、[`service`](#service)、[`instance`](#instance)、[`logs`](#logs) |
| 扩展与配置 | [`module`](#module)、[`adapter`](#adapter)、[`config`](#config)、[`db`](#db) |
| 环境与诊断 | [`venv`](#venv)、[`workspace`](#workspace)、[`doctor`](#doctor)、[`migrate`](#migrate) |
| 开发与文档 | [`tui`](#tui)、[`test`](#test)、[`new`](#new)、[`docs`](#docs) |

## 常见操作组合

### 创建并启动实例

```sh
akaribot init /srv/akaribot --adapter telegram --adapter web --locale zh_cn
akaribot run --status -I /srv/akaribot
akaribot run -d -I /srv/akaribot
```

`init` 完成后自动将实例写入注册表，后续在目录外可通过注册名或 `-I` 指定实例。

### 安装与加载模块

```sh
akaribot module available --kind module -I /srv/akaribot
akaribot module add dice -I /srv/akaribot
akaribot module load dice -I /srv/akaribot
```

`add` 将代码写入实例，`load` 使其参与命令匹配。具体群聊或频道使用前还需在聊天中发送 `~module enable dice`。

### 配置与冲突排查

```sh
akaribot config placeholders -I /srv/akaribot
akaribot config schema --table bot_telegram -I /srv/akaribot
akaribot config set enable true --table bot_telegram -I /srv/akaribot
akaribot doctor --strict
```

### 构建与预览文档站点

```sh
akaribot docs list -I /srv/akaribot
akaribot docs build --force -I /srv/akaribot
akaribot docs serve -I /srv/akaribot
```

日常编写文档时优先使用 `akaribot docs dev`，支持文件监听与热更新。

## init

创建实例目录、写入 `akaribot.toml`、安装 core 与适配器并生成最小配置：

```sh
akaribot init ./bot --locale zh_cn --adapter telegram --adapter discord
```

- `path`：实例目录，默认当前目录。`--adapter` / `--module` 可多次指定，默认适配器为 `telegram`。
- `--minimal`：跳过 core extras 与表情资源包。`--extra` 追加额外依赖组，两者互斥。
- `--no-venv`：不由 CLI 托管 venv。`--workspace-root` / `--dev`：从本地源码安装。`--python`：指定创建 venv 所用解释器。
- `--skip-config-sync`：跳过安装后的配置同步，用于 core 配置模块尚未就绪时。
- `--non-interactive`：跳过交互提问。同时支持 `--offline`、`--dry-run`、`--force`、`--verbose` / `-v`。

## run

启动、停止、重启或查看实例状态。未识别参数原样透传给 core 的 `run` 入口。

- `-a` / `--adapter`：仅启动指定适配器，可多次指定。
- 默认前台运行。`-d` / `--detach` 在后台启动，等待获取 `.bot.lock` 后才报告成功。`--foreground` 显式保持前台，与 `-d` 互斥。
- `--stop`、`--restart`、`--status` 互斥。`--restart` 等价于停止后后台启动，`--timeout` 控制停止等待秒数（默认 `20`）。
- `--no-auto-migrate`：启动时跳过数据库迁移。
- 后台控制台输出写入 `logs/RunConsole_<日期>.log`，进程号记录于 `.bot.lock`。`--status --json` 返回运行状态、锁文件与日志路径。

## service

将 CLI 安装为系统常驻服务，依据注册表中的自启与崩溃重启策略守护实例。

- `install [--dry-run] [--force]`：写入并注册服务单元（macOS 使用 launchd，Linux 使用 systemd 用户单元，Windows 暂不支持）。
- `uninstall`：注销并删除服务单元。
- `status [--json]`：检查安装与注册状态。
- `supervise [--once] [--interval 5] [--max-restarts 5] [--backoff 2]`：由服务单元调用的守护循环。默认每 5 秒检查一次，单实例最多连续重启 5 次，退避间隔自 2 秒起逐次翻倍。`--once` 仅运行一轮。

服务启动时同时核对自启策略与上次运行状态。仅开启崩溃重启而未开启开机自启的实例不会在开机时自动拉起。

## test

在实例环境中运行 `akaribot.testing`（需要先安装 `akari-bot-testing`，缺失时会输出安装提示）。

- `path`：测试文件或目录，省略时运行全部默认根目录。单文件传入包内路径，如 `packages/akari-bot-core/tests/test_registry.py`。
- `--ci`：非交互模式，设置 `CI=1` 并跳过人工复核用例，避免卡在 `input()`。
- `--coverage`：收集覆盖率。`--case`：仅运行名称包含指定子串的用例，可多次指定。

测试使用临时配置目录与内存 SQLite。仓库根目录的 `tester.py` 为同一运行器的兼容入口。

## module

管理模块与适配器的安装、卸载、更新与全局加载。生效状态分三层：安装（代码写入实例）、全局加载（参与命令匹配）、场景启用（聊天内执行 `~module enable`）。

- `list [--kind <分组>] [--json]`：列出已安装的模块与适配器。
- `available [--kind <分组>] [--search <词>] [--refresh] [--offline] [--json]`：列出可安装包并标注已安装项。
- `add [包名] [--dist <发行名>] [--version <版本>] [-e <路径>] [--git <URL>] [--ref <引用>] [--subdir <子目录>] [--extra <组>] [--kind <分组>] [--force] [--offline] [--dry-run]`：依次执行解析、检查、安装、补充配置与迁移。
- `remove <名> [--cascade] [--force] [--purge-data] [--yes]`：默认保留配置与数据。`--cascade` / `--force` 越过反向依赖检查，`--purge-data` 一并清理配置与数据。
- `update [名…] [--all] [--force] [--yes] [--non-interactive] [--defer-runtime] [--dry-run] [--json]`：包名与 `--all` 至少提供一项。`--json` 输出含 `updated`、`failed`、`skipped`、`reload_pending` 与 `restart_required`。
- `status [--json]`：查看全局加载状态。
- `load <名> [--json]` / `unload <名> [--json]`：启用或停用全局加载（保留代码与配置），仅在实例运行中可用。

## config

- `list [--json]`：列出已有配置表。`schema --table <表> [--json]`：查看字段类型、默认值、注释与占位状态。
- `placeholders [--json]`：统计待填写占位符，仅统计不阻止启动。
- `get <键> --table <表>`、`set <键> <值> --table <表>`：单项读写。`set` 按模板转换类型并自动将密钥写入 `_secret` 表。
- `open [--table <表>]`：使用 `VISUAL` / `EDITOR` 打开文件。`edit`：提示表单、原始文本与外部编辑器三种方式。

表名以 `list` / `schema` 输出为准。带 `-<实例 ID>` 后缀的实例表不能用基础表名替代。

## db

- `tables [--json]`：列出 core 注册的数据表。
- `rows <表> [--limit 20] [--offset 0] [-f <条件>] [-q <搜索>] [--order-by <列[:asc|desc]>] [--no-count]`：分页读取（每页最多 200 条）。
  - `-f` 形如 `<列><运算符><值>`，支持 `=`、`!=`、`>`、`>=`、`<`、`<=`、`~`、`!~`、`^`、`$`（`null` 表示空值），多次指定按 AND 组合。
  - `-q` 对所有文本列做不区分大小写的包含匹配。`--no-count` 跳过总条数统计以避免全表扫描。
- `set <表> --key <主键> --set <列>=<值>…`：单次 UPDATE 写入多列。
- `insert <表> --set <列>=<值>…`、`delete <表> --key <主键> [--yes]`：新增或删除记录。

## instance

实例注册表默认位于 `~/.akaribot/instances.toml`，可通过 `AKARIBOT_HOME` 修改目录。

- `list [--json]`：列出本机实例、运行状态与服务策略。
- `add <目录> [--name <名>] [--locale <语言>]`：仅登记已有目录，不创建文件也不安装包。
- `remove <名> [--yes]`：从注册表移除记录，保留实例目录。
- `use <名>`：设为默认实例。
- `policy <名> [--autostart|--no-autostart] [--restart-on-crash|--no-restart-on-crash]`：配置守护策略。

## adapter

- `list [--json]`：按平台分组列出适配器实例。JSON 中的 `installed_platforms` 包含 core 清单中全部已安装平台。
- `instance add <平台> [实例 ID]`：生成 `config/bot_<平台>[-<实例 ID>].toml` 并将 `enable` 设为 `false`，填写凭据后再启用。
- `instance remove <平台> [实例 ID] [--dry-run]`：仅删除配置文件，保留场景与用户数据。

实例 ID 仅限小写字母、数字与下划线（1–24 位），省略表示默认实例。该 ID 是 `target_id` 前缀的一部分，创建后不可修改或重命名。

## venv

管理实例虚拟环境的依赖清单与托管模式。

- `status [--json]`：查看解释器路径、托管模式、已安装包与清单记录。
- `add <spec> [--upgrade] [--no-save] [--dry-run]`：安装运行库，默认写入实例清单供重建时恢复，`--no-save` 仅安装不记录。
- `remove <包名> [--no-save] [--dry-run]`：卸载运行库并默认移出清单。
- `adopt [--python <路径>] [--keep-source] [--force] [--yes]`：切换为 CLI 托管 venv，复制并校验完成后才移除旧环境包。
- `release [--keep-source] [--yes]`：放弃托管，将包迁移回目标环境。
- `recreate [--python <路径>] [--yes]`：按清单重建 venv，用于 Python 次版本升级后修复环境。

## workspace

迁移仓库克隆目录后，同步实例记录的工作区根目录，并把 venv 中的可编辑安装指针更新至新路径。

- `show [--json] [--links]`：显示记录的工作区根目录、目录是否存在、自实例目录向上检测到的路径，以及可编辑安装指针同步状态。`--links` 逐条列出包名、当前指向与目标指向。
- `set [路径] [--dry-run] [--no-relink] [--json]`：写入工作区根目录并同步指针。省略路径时自动向上检测，显式路径必须为工作区根目录本身。

同步操作会改写 `[dev] workspace_root`、`_editable_impl_*.pth`、`direct_url.json` 以及 `RECORD` 中对应行的哈希与字节数。

工作区缺少同名包时保持原指针不变并标记为 `unknown`。

## doctor

检查多实例间的端口冲突、重复登录信息以及缺少对应适配器的孤立配置。`--json` 供 CI 解析，`--strict` 将告警视为失败。

该命令仅覆盖上述三项检查，网络、依赖版本与文档工具链分别由运行、安装与文档命令负责。

## new

- `module|adapter <名> [--dest <目录>] [--no-add]`：生成包脚手架并初始化 git 仓库。默认直接安装至当前实例并开启全局加载与自启，仅生成文件时传入 `--no-add`。

## docs

汇总已安装包的 `docs/` 生成并构建 VitePress 站点，站点配置位于实例根目录 `docs.toml`。完整配置与主题说明参见[文档引擎](docs-engine.md)。

- `list [--query <词>] [--kind <分组>] [--json]`：列出参与构建的包、分类、页面与目录警告。
- `build [--package <key>…] [--all] [--force] [--offline] [--json]`：生成源码并调用 VitePress 构建，`--package` 可多次指定或逗号分隔。
- `sync-theme [--repo <路径>] [--json]`：将主题模板 submodule 同步至远端最新提交，不暂存父仓库 gitlink。
- `install-deps [--json]`：仅安装主题所需 Node 依赖。
- `serve [--host 127.0.0.1] [--port 4173] [--open] [--no-build] [--json]`：构建并启动本机静态预览至 Ctrl+C。
- `dev [--host 127.0.0.1] [--port 5173] [--open] [--offline] [--interval 0.6] [--package <key>…] [--json]`：监听文档与主题变动，差分同步至 `cache/docs/dev` 并运行开发服务器。
- `deploy [--provider vercel|s3] [--dry-run] [--delete] [--yes] [--json]`：发布至 Vercel 或 S3，密钥仅从环境变量读取，`--delete` 仅在 S3 下清理多余对象。
- `status [--json]` / `clean [--yes]`：查看工具链与构建部署记录，或清空 `cache/docs`。

## tui

启动终端交互界面。`--self-check` 在无终端环境下校验资源、样式与交互，`--headless` 完成基础读取后退出，`--no-mouse` 关闭鼠标追踪。详情参见[终端界面](tui.md)。

## logs

读取实例 `logs/` 目录下最新日志（文件名形如 `<进程>[_debug]_<日期>.log`）。

- `--process <进程>`：限定进程前缀。`--info` / `--debug`：限定日志级别文件。
- `--lines <N>`：首次输出的末尾行数，默认 `50`。`--follow`：持续追踪新增行至 Ctrl+C。
- `--path`：仅输出文件路径。`--json`：输出单行 JSON。

## migrate

```sh
akaribot migrate legacy <旧项目> -I <新实例目录> --dry-run
```

旧项目必须包含 `bot.py`、`core/`、`modules/` 与 `config/config.toml`。

迁移过程只读旧目录、可重复执行，报告写入新实例根目录 `migration-report.md`，支持 `--workspace-root` / `--dev`、`--skip-install`、`--no-venv`、`--dry-run`、`--force`、`--offline` 与 `-v`。

## 环境变量

| 变量 | 作用 |
| --- | --- |
| `AKARI_INSTANCE_DIR` | 未传入 `--instance` 时的默认实例根目录（显式参数优先） |
| `AKARIBOT_HOME` | 实例注册表所在目录，默认 `~/.akaribot` |
| `AKARIBOT_PYTHON` | 非托管模式下启动实例子进程所用解释器 |
| `AKARIBOT_CLI_BIN` | TUI 调用 CLI 时使用的可执行路径（打包产物可据此指向二进制） |
| `VISUAL` / `EDITOR` | `config open` 打开文件时按此顺序选择的外部编辑器 |

`AKARI_CONFIG_PATH` 由 CLI 在拉起 core 子进程时自动注入，通常无需手动设置。

## 相关文档

- [CLI 与 TUI 概览](index.md)
- [自搭建指南](self-hosting.md)
- [终端界面](tui.md)
- [文档引擎](docs-engine.md)
