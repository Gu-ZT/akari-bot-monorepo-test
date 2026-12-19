# 自搭建指南

本指南以终端界面（TUI）为主线，涵盖安装 CLI、创建实例、接入平台与常驻运行。自动化或无界面服务器部署直接参见[高阶命令行用法](#高阶命令行用法)。

## 准备环境

### 核心概念

- **命令行工具（CLI）**：`akaribot` 命令与 TUI，安装在实例环境之外，负责创建、启动与检查实例。
- **实例**：保存配置、数据库、日志、缓存与独立 Python 环境的目录，各实例可单独升级。
- **core**：机器人的核心运行时。
- **适配器**：连接具体聊天平台（例如 Telegram、QQ、Discord、Web）。
- **模块**：提供具体命令与功能（例如查询、订阅、小游戏）。

### 环境要求

- **Python**：版本要求以包内 `pyproject.toml` 的 `requires-python` 字段为准。
- **[uv](https://docs.astral.sh/uv/)**：用于创建实例虚拟环境（venv）并安装包。
- **Node.js 与 `npm`**（可选）：仅在本机构建文档站点时需要，版本以主题的 `docs-theme.json` 为准。

默认数据库为 SQLite（`sqlite://database/save.db`）。改用 MySQL 时，将密钥表中的 `db_path` 替换为 MySQL 连接字符串。默认初始化已包含 `mysql` 可选依赖组（extra），指定 `--minimal` 时需单独补充安装。

### 安装 CLI

将 CLI 安装为独立工具，避免放进实例虚拟环境：

```sh
uv tool install akari-bot-cli
akaribot --version
```

从仓库源码直接运行时，先在仓库根目录同步依赖，后续命令中的 `akaribot` 替换为 `.venv/bin/akaribot`：

```sh
uv sync --all-extras --dev
.venv/bin/akaribot --version
```

## 打开 TUI 并创建实例

在可交互终端运行 `akaribot`（或 `akaribot tui`）。本机尚无实例时，CLI 会先询问是否在当前目录初始化。打开后默认进入概览页，左侧为页面分组，右侧为实例清单与状态摘要。

![概览页：左侧为按用途分组的页面列表，右侧为实例清单与当前实例的状态摘要](assets/tui-overview.png)

选中实例后按 `Enter` 键可切换当前实例。按 `n` 键选择“新建实例”，确认以下 2 项：

| 字段 | 说明 |
| --- | --- |
| 实例目录 | 实例保存位置，例如 `/srv/akaribot`（目录不存在时自动创建） |
| 运行环境 | 默认选择“创建独立环境（推荐）”，由实例独立管理环境，已有环境时可选“使用当前 Python 环境” |

实例语言跟随当前界面语言。确认后，界面会调用 `akaribot init` 创建目录与虚拟环境、安装 core 与默认 Telegram 适配器并执行数据库迁移，通常耗时数分钟。初始化时同时安装其他适配器的方式参见[高阶命令行用法](#高阶命令行用法)。

## 填写核心配置

进入“配置”页，在左侧选中 `config` 配置表，右侧显示表单字段。

![配置页中的 config 配置表：左侧为配置表清单，右侧为表单字段与字段说明](assets/tui-config-form.png)

首次部署重点核对 3 项：

- `base_superuser`：超级用户的发送者 ID。默认值为上游预设值，自建实例填自己的账号 ID，也可留空。
- `db_path`：默认指向 SQLite，通常保持默认。
- `proxy`、`ffmpeg_path`：无对应环境时留空。

编辑与保存操作：

- 配置项分为常规项与密钥项，密钥项以密码框显示，页面顶部标注密钥项与待填写项数量。
- 按 `Enter` 键切换下一项，按 `Ctrl+S` 键保存。填入实际值后占位符提示自动消失。
- 按 `f` 键切回表单模式，按 `t` 键切至原始文本模式，按 `o` 键用外部编辑器打开。保存后提示重载时按提示操作。

## 接入聊天平台

默认安装的 Telegram 适配器尚未创建实例。进入“适配器”页完成接入：

1. 按 `n` 键新建实例并选择 Telegram。
2. 填写实例 ID（例如 `main`）。仅限小写字母、数字与下划线，长度为 1 到 24 个字符，创建后不可修改。
3. 在配置表单中填入 `telegram_token`（Bot Token），并将 `enable` 设为 `true`。
4. 按 `Ctrl+S` 键保存。

实例配置保存在 `config/bot_telegram-main.toml`，字段如下：

<ModuleConfigFields table="bot_telegram" />

![配置页中的 Telegram 配置表：左侧为配置表清单，右侧为 enable、API 地址与 Bot Token 等字段](assets/tui-config.png)

接入 Web、Discord、QQ 等其他平台时，先在“适配器”页按 `i` 键安装对应平台，再按 `n` 键创建实例并填写配置。账号与 Token 的申请方式参见对应适配器文档。

## 启动机器人并启用模块

### 启动与验证连通性

进入“运行”页，按 `s` 键启动当前实例。确认后进程转入后台，状态每 2 秒刷新一次。

![运行页：表格列出实例的运行状态、PID 与启动时间，下方为启动、停止、重启与刷新操作](assets/tui-run.png)

在群聊或私聊中发送 <CommandInline command="help" />，收到回复即连通成功。按 `x` 键停止，按 `Ctrl+R` 键重启。退出 TUI 后机器人继续在后台运行。

### 安装与启用模块

进入“模块”页，按 `i` 键安装所需模块。

![模块页：左侧为模块清单与加载状态列，右侧为所选模块的分发名与提供模块](assets/tui-modules.png)

模块生效经过 3 个独立层级：

1. **安装**：按 `i` 键将代码写入实例环境。
2. **全局加载**：选中模块后按 `e` 键切换加载状态，使其参与命令匹配。
3. **场景启用**：在目标群聊或频道发送 <CommandInline command="module enable <模块名称>" />。

## 长期运维

### 设置常驻服务

确认运行正常后，回到“概览”页按 `m` 键打开服务与策略菜单：

- **自动启动**：系统服务启动时自动拉起该实例。
- **崩溃重启**：实例异常退出后由守护服务自动重启。
- **安装服务**：将守护进程注册为系统常驻服务。

Windows 不支持系统服务后端，改用任务计划程序或容器编排工具。服务启动时仅拉起已启用“自动启动”的实例。

### 更新与备份

- **更新**：在“模块”页按 `r` 键刷新，再按 `U` 键更新选中项或全部已安装包（含 core、适配器与模块）。更新前先备份数据。
- **重载**：更新后界面会尝试自动重载，需要重启时前往“运行”页按 `Ctrl+R` 键。
- **备份范围**：定期备份以下包含实例状态的目录与文件：

| 路径 | 内容 |
| --- | --- |
| `akaribot.toml` | 实例元数据 |
| `config/` | 配置表与密钥 |
| `data/` | 模块数据与实例私有数据 |
| `database/` | SQLite 数据库 |
| `assets/private/` | 实例私有资源 |

`cache/`、`logs/` 与 `.venv/` 无需备份。恢复时将备份复制回实例根目录即可。

### 排查常见问题

- **诊断页**：检查端口冲突、重复登录信息与孤立配置。
- **日志页**：按 `m` 键切换日志级别，按 `/` 键过滤关键词，在左侧列表切换不同进程日志。
- **配置页**：确认适配器 `enable` 为 `true`，且 Token 无多余空格。
- **运行页**：核对进程状态，必要时停止后重新启动。
- **适配器页与模块页**：配置表缺失时在对应页面重新安装包，通过安装流程补齐配置表。

![日志页：左侧为进程清单与各进程的文件数，右侧为正在跟踪的日志内容](assets/tui-logs.png)

### TUI 高频键位速查

| 键 | 作用 |
| --- | --- |
| `q` / `Ctrl+Q` | 退出界面 |
| `?` | 查看当前页与全局键位 |
| `Ctrl+←` / `Ctrl+→` | 切换上一页 / 下一页 |
| `↑` / `↓` / `Enter` | 选择并打开 |
| `←` / `→` | 收起 / 展开侧边栏分组 |
| `r` | 刷新当前页 |
| `Ctrl+S` | 保存当前编辑内容 |
| `Esc` | 返回或取消当前操作 |

完整键位参见[终端界面](tui.md)。

## 高阶命令行用法

自动化脚本、批量部署与容器环境可直接使用 CLI 子命令。示例：

```sh
# 创建实例并指定适配器或模块
akaribot init /srv/akaribot --adapter telegram --adapter web
akaribot init /srv/akaribot --module wiki

# 后台运行与系统服务
akaribot run -d
akaribot service install
akaribot service status

# 配置与模块管理
akaribot config list
akaribot config schema --table config
akaribot module add wiki
akaribot module update --all

# 实例状态与诊断
akaribot instance list
akaribot doctor
akaribot logs --follow
```

容器部署时将实例目录挂载进容器，通过 CLI 启动。完整参数参见[命令参考](commands.md)。

## 相关文档

- [命令参考](commands.md)：所有子命令与选项
- [终端界面](tui.md)：TUI 完整页面与键位说明
- [配置](../../../../akari-bot-core/akaribot/core/docs/config.md)：配置表、密钥与双层合并机制
- [适配器开发](../../../../akari-bot-core/akaribot/core/docs/adapter-development.md)：编写新的平台适配器
- [模块开发](../../../../akari-bot-core/akaribot/core/docs/module-development.md)：编写第一个功能模块
- [常见问题](../../../../akari-bot-core/akaribot/core/docs/faq.md)：启动、权限与平台排查
