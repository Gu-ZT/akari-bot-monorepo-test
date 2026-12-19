# 从旧版迁移到按包发布

旧版 AkariBot 将机器人与全部模块放在同一个仓库，靠 `git pull` 更新。新版将 core、模块与适配器拆分为独立包，改由 `akaribot` CLI 管理实例。

常规迁移直接运行 `akaribot migrate legacy <旧项目路径>` 即可完成。需要逐项控制或排查问题时，按手动迁移步骤操作。

## 变化概览

| 项 | 旧版 | 新版 |
| --- | --- | --- |
| 获取更新 | `git pull` + `uv sync`（机器人内的 `~update`） | `akaribot module update --all`（机器人内的 `~update` 转由 CLI 执行） |
| 模块 | 随仓库内置，全部可用 | 通过 `akaribot module add <名>` 按需安装，代码仅存在于实例虚拟环境（venv） |
| 依赖 | 整个仓库统一声明 | 每个包各自声明，实例 venv 内统一解析 |
| 配置与数据 | 仓库根目录下的 `config/`、`database/`、`data/` | 实例根目录下的同名目录，位置不变 |
| 多账号 | 每个平台 1 份配置 | 同一平台可通过 `akaribot adapter instance add <平台> <实例 ID>` 创建多个实例 |

## 自动迁移

示例：

```sh
akaribot migrate legacy <旧项目路径> --workspace-root <仓库路径>
```

迁移过程保持旧项目原样。说明：

- **校验与映射**：检查旧项目是否包含 `bot.py`、`core/`、`modules/` 与 `config/config.toml`，并按多对一规则映射模块包（例如 `wikilog`、`weekly`、`weekly_rss` 归入 `akari-bot-module-wiki`）。
- **生成默认实例**：创建新实例、迁移配置与数据、安装对应包、转换数据库版本号，并生成 `migration-report.md`。默认实例 ID 为空、`client_name` 不变，历史 `target_id` 前缀与场景数据无需改写。
- **常用选项**：
  - `--dry-run`：试运行，仅输出迁移报告。
  - `--skip-install`：仅迁移文件，跳过数据库升级。
  - `--force`：覆盖同名文件。
- **失败续迁**：失败项写入报告的“需要人工处理”小节。处理完毕后重新运行同一命令即可续迁。

### 迁移前准备

正式迁移前先停止源实例，并备份配置、数据库与 `data/`。

- **SQLite 数据**：迁移程序会持有源目录的 `.bot.lock`，通过快照复制数据库与预写日志（WAL）并更新配置。缺少锁文件时先正常启动并停止 1 次（试运行除外），同时停止其他写入进程。
- **外部数据库**：MySQL 等外部数据库不支持自动复制，先导出至独立目标再按手动步骤迁移。
- **目录与保护**：复制根目录 `data/`，历史 `assets/` 仅补充缺失项。未指定 `--force` 时保留已有配置与数据库。路径含符号链接或存在绑定冲突时拒绝继续。

## 手动迁移步骤

新建一个独立的 `<实例目录>`（例如 `/opt/akaribot`），**不要**在旧仓库里就地升级。

1. **确认 Python 与 uv**：准备符合 `pyproject.toml` 版本要求的 Python 与 [uv](https://docs.astral.sh/uv/)。
2. **创建新实例**：

   ```sh
   akaribot init <实例目录> --locale zh_cn --adapter <平台>
   ```

   `--adapter` 可多次指定（例如 `telegram`、`discord`、`qqbot`、`onebot`、`web` 等已支持平台）。从本机源码安装时追加 `--workspace-root <仓库路径>`。

3. **迁移配置**：将旧仓库 `config/` 下的文件复制至 `<实例目录>/config/`。配置表名与文件名一一对应（例如 `config.toml`、`bot_telegram.toml`、`module_wiki.toml`）。复制后核对字段并填入实际值：

   ```sh
   akaribot config schema --table bot_telegram      # 查看该表全部键、类型、注释与占位情况
   akaribot config set telegram_token <值> --table bot_telegram
   ```

   安装模块或升级数据库前，将 `[secret].db_path` 改为目标副本或独立目标数据库的地址。SQLite 绝对路径和远程连接地址不得继续指向源部署。

4. **迁移数据**：将旧仓库的 `database/`、`data/` 以及存在自定义内容的 `assets/` 复制至实例根目录。首次启动时会自动执行数据库迁移，旧版本号由迁移系统转换。

5. **安装模块**：按旧部署实际使用的模块逐个安装。

   ```sh
   akaribot module available            # 列出可安装的包及其“已安装 / 可安装”状态
   akaribot module add wiki
   akaribot module add dice
   akaribot module list                # 核对已安装清单
   ```

   模块按需单独安装，仅已安装的模块会注册对应命令。自定义模块可从 git 仓库安装：

   ```sh
   akaribot module add --git https://github.com/<你>/<仓库>.git
   akaribot module add --git https://github.com/<你>/<仓库>.git --ref v1.0   # 固定到分支、标签或提交
   akaribot module add --git https://github.com/<你>/<仓库>.git --subdir packages/my-mod
   ```

   仓库中包的 `pyproject.toml` 必须声明 `akaribot.modules` 或 `akaribot.adapters` entry point。自定义包升级数据库结构后，重启实例以执行该包的迁移记录：

   ```sh
   akaribot run --stop
   akaribot run --detach
   ```

6. **启动与校验**：检查配置冲突并试启动实例。

   ```sh
   akaribot doctor                     # 检查端口冲突、登录信息重复与孤立配置
   akaribot run --detach               # 后台启动，控制台输出位于 <实例目录>/logs/RunConsole_<日期>.log
   akaribot run --status               # 运行状态与进程号
   akaribot run --stop                 # 停止（包含由界面或系统服务启动的实例）
   ```

   说明：

   - **前台运行**：使用 `akaribot run`。
   - **进程锁与停止**：进程号记录在 `<实例目录>/.bot.lock` 中，`run --stop` 据此终止进程，因此任何方式启动的实例都能通过它停止。
   - **后台会话**：后台实例运行在独立会话中，启动它的终端退出后实例仍继续运行。

## 迁移后的日常管理

### 使用终端界面（TUI）

运行 `akaribot tui` 即可管理实例、模块、配置与环境。无可用实例时，界面会先询问是否在当前目录创建新实例，或将已有目录写入本机实例列表。

- **自动注册**：启动时会将当前实例写入 `~/.akaribot/instances.toml`。
- **目录外启动**：在实例目录外启动且下级目录仅有 1 个实例时，界面会自动写入注册表并切换至该实例，因此在项目根目录也能直接打开。
- **无界面环境**：无法使用 TUI 时改用命令行子命令。

### 管理多个实例

单台计算机可管理多个实例，通过 `akaribot instance add <名> <路径>` 将其他目录加入列表。

界面概览页提供相同操作。在条目上按 Enter 键即可切换当前实例，按 `n` 键添加时输入框已预填当前实例目录，再按 Enter 键写入注册表。

### 安装额外运行库

第三方 SDK 或自打包的包可通过 `akaribot venv add <依赖声明>` 安装至实例环境：

- `--save`（默认）：同时写入 `akaribot.toml` 的 `runtime.requirements`，`venv recreate` 与 `venv adopt` 会按该列表补充安装。
- `--no-save`：仅安装至当前环境，重建后不保留。

卸载运行 `akaribot venv remove <包名>`。指定 `--no-save` 时仅卸载包并保留记录。界面环境页提供相同功能，并列出环境中**全部**已安装包（含 `httpx` 这类间接依赖）及其来源。

### 配置常驻服务与策略

需要开机自动启动或崩溃后自动重启时，按以下 2 步配置：

1. 运行 `akaribot service install` 安装常驻服务（macOS 写入 `~/Library/LaunchAgents`，Linux 写入 systemd 用户单元）。
2. 运行 `akaribot instance policy <名> --autostart --restart-on-crash` 为目标实例启用策略。

服务启动时仅恢复**已启用开机自动启动**且上次处于运行状态的实例。崩溃后自动重启由独立开关控制，与开机自动启动互不影响。

## 同一平台运行多个账号

迁移一律生成**默认实例**。默认实例的 `client_name` 与旧项目一致，历史场景数据（`target_id` 前缀）可原样沿用。同一平台需要新增账号时，创建新实例：

```sh
akaribot adapter list                          # 按平台列出全部实例
akaribot adapter instance add telegram work    # 创建新实例，写入 config/bot_telegram-work.toml 的 [bot_telegram-work]
akaribot doctor                                # 检测监听端口冲突与 2 个实例配置了同一账号
```

说明：

- 新实例的 `client_name` 带有 `-<实例 ID>` 后缀（例如 `Telegram-work`），`target_id` 与 `sender_id` 也携带新前缀，与默认实例数据互不干扰。
- 实例 ID 一旦启用即**不可更改**，修改涉及多张核心数据表与模块数据表的前缀迁移。需要更换 ID 时新建实例并迁移数据。
- `adapter instance add` 生成的配置默认将 `enable` 设为 `false`，填入登录信息后再手动启用。

## 机器人内更新

机器人内的 `~update` 交由 CLI 执行 `module update --all --defer-runtime`，安装包并同步配置后返回结果。数据库迁移和运行代码切换在下一次启动时完成，更新后按提示执行 `~restart`。

使用 `~update&restart` 时，更新完成后自动重启。宿主机也可直接执行：

```sh
akaribot module update --all
```

宿主机更新会执行数据库迁移和模块热加载。涉及数据结构的升级先停止实例并留存备份。仅需安装包并推迟至下次重启生效时，加上 `--defer-runtime`。

`akaribot venv recreate` 会在独立新环境中安装并验证后再替换原环境。最终路径验证失败时恢复原环境，失败的 `.new` 目录与已有的 `.old` 备份都会保留供排查。

## 已知限制

- **实例 ID 启用后不可更改**：实例 ID 关联既有数据，不支持重命名。更换 ID 需新建实例并迁移数据。
- **终端界面（TUI）兼容性**：Textual 界面仅在 macOS 上完成过无界面渲染与布局测试。Windows 终端、旧版控制台（conhost）、tmux 与窄屏幕 SSH 终端的表现尚未验证，显示异常时改用命令行子命令。
- **配置文件位置**：适配器实例配置保存在扁平路径 `config/<表名>.toml`。分层布局（`config/adapters/`）尚未启用，勿手动移动相关文件。

## 遇到问题时

排查环境与配置问题时，先收集以下诊断信息：

```sh
akaribot doctor                       # 环境检查
akaribot venv status                  # 实例 venv 的托管模式与已安装包数量
akaribot module list                  # 已安装清单
akaribot config schema --table <表名>  # 该表的全部键与注释
```

每个 `akaribot` 子命令均支持 `--help`。`module list`、`config schema` 等子命令指定 `--json` 时输出 JSON 格式，便于脚本处理。
