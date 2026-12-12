# CLI 与 TUI

`akaribot` 是 AkariBot 的实例管理工具，提供命令行子命令与终端交互界面（TUI）。

CLI 安装在实例虚拟环境之外，可以使用系统解释器安装，也可以作为独立工具安装。实例中的机器人、模块与适配器均由 CLI 通过子进程启动。

## 从哪里开始阅读

- **第一次自搭建机器人**：直接阅读[自搭建指南](self-hosting.md)，按界面引导完成初始化、配置与启动。
- **偏好交互式日常运维**：阅读[终端界面](tui.md)，掌握页面分组、快捷键与安全确认规则。
- **编写脚本、CI 或无界面服务器运维**：查阅[命令参考](commands.md)，了解各子命令参数与 `--json` 输出。
- **编写、预览或部署文档站点**：阅读[文档引擎](docs-engine.md)，配置 `docs.toml`、主题与发布流程。

## 文档地图

| 文档 | 内容 |
| --- | --- |
| [自搭建指南](self-hosting.md) | 从安装 CLI、创建实例、配置平台到常驻服务与备份的完整流程 |
| [终端界面](tui.md) | TUI 页面分组、快捷键、各页操作与后台任务机制 |
| [命令参考](commands.md) | 全部子命令的参数、选项、环境变量与常见操作组合 |
| [文档引擎](docs-engine.md) | VitePress 文档站点的汇总、配置、热更新预览与部署 |

## 安装

将 CLI 安装为独立工具后确认版本：

```sh
uv tool install akari-bot-cli
akaribot --version
```

运行环境需要满足 CLI 包声明的 `requires-python`，仓库内各包使用同一版本区间。

CLI 不依赖 `akaribot.core`。实例所需的 core、适配器与模块，由 `akaribot init` 安装至实例独立的虚拟环境中。

## 实例解析与目录结构

### 实例解析顺序

多数子命令需要一个实例根目录（包含 `akaribot.toml` 的目录），解析顺序固定如下：

1. `--instance` / `-I` 显式指定的路径。
2. 环境变量 `AKARI_INSTANCE_DIR`。
3. 自当前目录向上逐级查找 `akaribot.toml`。

若三种方式均未找到实例，命令会报错并提示先执行初始化或指定目录。

直接运行 `akaribot` 或 `akaribot tui` 时属于例外：未找到实例时，界面改用注册表中的默认实例。

注册表位于 `~/.akaribot/instances.toml`，由 `akaribot instance` 子命令维护。

### 实例目录结构

| 路径 | 内容 |
| --- | --- |
| `akaribot.toml` | 实例元数据（名称、语言、venv、解释器与来源） |
| `config/` | 扁平配置表，`<表名>.toml` |
| `data/` | 模块数据与实例私有资产 |
| `database/` | 默认 SQLite 数据库 |
| `logs/` | 进程日志，文件名形如 `<进程>[_debug]_<日期>.log` |
| `cache/` | 可清理的缓存，包括文档站点生成产物 |
| `.bot.lock` | 运行锁，记录持锁进程与启动参数 |

## 子命令速查

| 分类 | 子命令 | 用途 |
| --- | --- | --- |
| 实例与运行 | `init` | 创建实例、写入元数据、安装 core 与适配器 |
| | `run` | 前台或后台启动、停止、重启与查看状态 |
| | `service` | 安装常驻服务并守护本机实例 |
| | `instance` | 本机实例列表、默认实例与服务策略 |
| | `logs` | 查看、跟踪与按级别筛选实例日志 |
| 扩展与配置 | `module` | 模块与适配器的安装、卸载、更新与全局加载 |
| | `adapter` | 查看、添加与删除适配器实例 |
| | `config` | 配置表、字段、读写与外部编辑器 |
| | `db` | 浏览数据库表与数据项，按主键写入 |
| 环境与诊断 | `venv` | 管理实例 venv（接管、交还或重建） |
| | `workspace` | 同步实例的工作区位置与可编辑安装指针 |
| | `doctor` | 检查端口冲突、重复登录信息与孤立配置 |
| | `migrate` | 将旧版布局的项目迁移为新实例 |
| 开发与界面 | `tui` | 启动交互界面，或执行界面自检 |
| | `test` | 在实例环境中运行自研测试框架 |
| | `new` | 生成模块包或适配器包的脚手架 |
| | `docs` | 汇总已安装包文档，构建、预览与部署 VitePress 站点 |

完整选项与示例参见[命令参考](commands.md)。

## 进阶机制

### 与 core 的子进程边界

CLI 进程不导入 core。凡是需要 core 参与的读写操作，一律交由实例解释器以子进程执行：

```sh
<实例>/.venv/bin/python -m akaribot.core.entrypoints.<入口> ...
```

CLI 向子进程注入 `AKARI_INSTANCE_DIR` 与 `AKARI_CONFIG_PATH`，由命令层解析标准输出与退出码。

- **进程内直接读取**：目录结构、锁文件、日志文件与注册表等本机状态。
- **交由子进程执行**：配置结构、模块清单、数据库读写与环境检查。

使用 Nuitka 打包后，`sys.executable` 指向二进制文件本身，CLI 不使用它启动实例进程。

非托管模式下的解释器由 `system_python()` 解析，并支持通过 `AKARIBOT_PYTHON` 覆盖。

### 界面与命令的关系

在可交互终端直接运行 `akaribot` 或执行 `akaribot tui` 即可进入界面。

界面的所有写入操作同样通过 `akaribot <子命令>` 子进程执行，参数校验与确认逻辑统一收敛在命令层。

### 本地化

界面文案由 CLI 内置语言文件提供，可通过全局选项 `--lang zh_cn` 或 `--lang en_us` 指定本次调用语言。

实例默认语言在 `akaribot init --locale` 时写入元数据，`--lang` 仅影响本次调用。

## 相关文档

- [自搭建指南](self-hosting.md)
- [终端界面](tui.md)
- [命令参考](commands.md)
- [文档引擎](docs-engine.md)
- [核心运行时文档](../../../../akari-bot-core/akaribot/core/docs/index.md)
