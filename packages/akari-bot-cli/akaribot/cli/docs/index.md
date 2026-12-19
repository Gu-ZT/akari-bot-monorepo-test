# CLI 与 TUI

`akaribot` 是 AkariBot 的实例管理工具，提供命令行子命令与终端界面（TUI）。

CLI 安装在实例环境之外，可以使用系统解释器安装，也可以作为独立工具安装。实例中的机器人、模块与适配器均由 CLI 通过子进程启动。

## 阅读指引

- **第一次自搭建机器人**：直接阅读[自搭建指南](self-hosting.md)，按界面引导完成初始化、配置与启动。
- **偏好交互式日常运维**：阅读[终端界面](tui.md)，掌握页面分组、快捷键与安全确认规则。
- **编写自动化脚本、配置 CI 或维护无界面服务器**：查阅[命令参考](commands.md)，了解各子命令参数与 `--json` 输出。
- **编写、预览或部署文档站点**：阅读[文档引擎](docs-engine.md)，配置 `docs.toml`、主题与发布流程。

## 文档地图

| 文档 | 内容 |
| --- | --- |
| [自搭建指南](self-hosting.md) | 从安装 CLI、创建实例、配置平台到常驻服务与备份的完整流程 |
| [终端界面](tui.md) | TUI 页面分组、快捷键、各页操作与后台任务机制 |
| [命令参考](commands.md) | 全部子命令的参数、选项、环境变量与常见操作组合 |
| [文档引擎](docs-engine.md) | VitePress 文档站点的汇总、配置、热更新预览与部署 |

## 安装

请使用以下命令将 CLI 安装为独立工具并确认版本：

```sh
uv tool install akari-bot-cli
akaribot --version
```

运行环境需要满足 CLI 包声明的 `requires-python`，仓库中各成员包使用同一版本区间。

CLI 独立于实例环境运行。实例所需的 core、适配器与模块，由 `akaribot init` 安装至独立的实例虚拟环境（venv）中。

## 实例解析与目录结构

### 实例解析顺序

多数子命令需要一个实例根目录（包含 `akaribot.toml` 的目录），解析顺序固定如下：

1. 通过 `--instance` 或 `-I` 明确指定的路径。
2. 环境变量 `AKARI_INSTANCE_DIR`。
3. 从当前目录向上逐级查找到的 `akaribot.toml` 所在目录。

若 3 种方式均未找到实例，命令会输出异常提示，要求先初始化实例或指定实例目录。

直接运行 `akaribot` 或 `akaribot tui` 时属于例外。若当前路径下未找到实例，界面会改用注册表中的默认实例。

注册表位于 `~/.akaribot/instances.toml`，由 `akaribot instance` 子命令维护。

### 实例目录结构

| 路径 | 内容 |
| --- | --- |
| `akaribot.toml` | 实例元数据（名称、语言、venv、解释器与来源） |
| `config/` | 配置表文件，形如 `<表名>.toml` |
| `data/` | 模块数据与实例私有资产 |
| `database/` | 默认 SQLite 数据库 |
| `logs/` | 进程日志，文件名形如 `<进程>[_debug]_<日期>.log` |
| `cache/` | 可清理的缓存，包括文档站点生成产物 |
| `.bot.lock` | 运行锁，记录持锁进程与启动参数 |

## 子命令速查

<CliCommandList />

完整选项与示例参见[命令参考](commands.md)。

## 进阶机制

### 与 core 的子进程边界

CLI 与 core 通过子进程隔离。需要 core 参与的读写操作均由实例解释器作为子进程执行，调用形式如下：

```sh
<实例>/.venv/bin/python -m akaribot.core.entrypoints.<入口> ...
```

CLI 向子进程注入 `AKARI_INSTANCE_DIR` 与 `AKARI_CONFIG_PATH`，由命令层解析标准输出与退出码。读写职责划分如下：

- **进程内直接读取**：目录结构、锁文件、日志文件与注册表等本机状态。
- **交由子进程执行**：配置结构、模块清单、数据库读写与环境检查。

使用 Nuitka 打包后，`sys.executable` 指向二进制文件本身，因此 CLI 始终通过实例记录的虚拟环境解释器或系统 Python 解释器启动实例子进程。

未启用托管虚拟环境时，CLI 通过 `system_python()` 解析系统 Python 解释器，并支持通过 `AKARIBOT_PYTHON` 覆盖。

### 界面与命令的关系

在可交互终端直接运行 `akaribot` 或执行 `akaribot tui` 即可进入界面。

界面的所有写入操作同样通过 `akaribot <子命令>` 子进程执行，参数校验与确认逻辑统一维护在命令层。

### 本地化

界面文案由 CLI 内置语言文件提供，可通过全局选项 `--lang zh_cn` 或 `--lang en_us` 指定本次调用语言。

执行 `akaribot init --locale` 时会将实例默认语言写入元数据，`--lang` 仅影响本次调用。

## 相关文档

- [自搭建指南](self-hosting.md)
- [终端界面](tui.md)
- [命令参考](commands.md)
- [文档引擎](docs-engine.md)
- [核心运行时文档](../../../../akari-bot-core/akaribot/core/docs/index.md)
