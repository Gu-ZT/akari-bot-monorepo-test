# 常见问题

本文汇总日常使用、部署更新与参与贡献中的常见问题。权限模型、模块开发与 CLI 运维详情分别参见[权限](permissions.md)、[模块开发](module-development.md)与 [CLI 文档](../../../../akari-bot-cli/akaribot/cli/docs/index.md)。

## 使用与故障排查

### 查看帮助与文档

在会话中发送 <CommandInline command="help" /> 查看模块列表，发送 <CommandInline command="help <module>" /> 查看指定模块的命令语法与权限要求。常用选项如下：

- `--legacy`：明确输出纯文本或表格版本。
- `--img`：明确输出图片渲染版本（平台不支持图片时自动回退至纯文本）。

在本机预览或构建文档站点时，可执行以下命令：

```sh
akaribot docs list
akaribot docs build
akaribot docs serve
```

文档构建需要 Node.js 与 npm（版本要求以主题清单为准），构建产物位于实例目录 `cache/docs/`。

<CommandInline command="help" /> 面板底部的在线链接读取自 `config.toml` 的 `help_url` 与 `help_page_url`。

### 模块无响应或未启用

模块是否生效取决于以下 3 项独立状态，请按表逐项确认：

| 状态 | 检查命令 | 修改命令 |
| --- | --- | --- |
| 已安装 | `akaribot module list` | `akaribot module add <包名>` |
| 全局加载 | `akaribot module status` | `akaribot module load <模块名称>` |
| 场景启用 | <CommandInline command="module list" /> | <CommandInline command="module enable <模块名称>" /> |

说明：

- 声明 `base=True` 的基础模块始终启用，常规模块需要由场景管理员执行 <CommandInline command="module enable" />。声明 `required_superuser` 的模块仅允许超级用户启用，<CommandInline command="module enable all" /> 会跳过此类模块。
- 若模块已启用仍无响应，请核对平台能力与机器人权限。其中 `rss` 模块需要 `support_rss`，`regex` 与 `event` 模块需要 `read_all_messages`。缺少 `required_bot_permissions` 时，<CommandInline command="module enable" /> 会提示缺失项。
- 机器人被禁止发言或发送者处于封禁状态时，模块会静默拒绝响应。

### 提示权限不足

权限分为普通用户、场景管理员、超级用户与基础超级用户 <DocMetric name="core.permission_levels" /> 层（参见[权限](permissions.md)）：

- 场景管理命令被拒绝时，可由现有场景管理员执行 <CommandInline command="admin add <用户 ID>" />，或由平台原生管理员操作。
- 超级用户命令被拒绝时，可由现有超级用户执行 <CommandInline command="superuser add <用户 ID>" />。
- 仅单个 `required_superuser` 模块被拒绝时，可由超级用户执行 <CommandInline command="auth add <用户 ID> <模块>" /> 授予单模块权限。
- `base_superuser` 仅能通过 `config.toml` 维护。

## 部署与更新

### 自建实例

运行环境需要满足仓库 `pyproject.toml` 声明的 Python 版本以及 [uv](https://docs.astral.sh/uv/) 包管理器要求。

以下示例展示初始化并启动实例的步骤：

```sh
uv tool install akari-bot-cli
akaribot init /opt/akaribot --adapter telegram
cd /opt/akaribot
akaribot config schema --table bot_telegram
akaribot doctor
akaribot run
```

说明：

- `akaribot init` 默认安装品牌资产、表情与常规可选依赖。指定 `--minimal` 时仅安装最小核心依赖。
- 按 `config schema` 输出填写适配器登录信息，通过 `akaribot config set <字段> <值> --table <表名>` 写入的值会自动按模板类型转换。
- 模块通过 `akaribot module add <包名>` 安装。历史部署迁移参见[命令参考中的 migrate](../../../../akari-bot-cli/akaribot/cli/docs/commands.md#migrate)。

### 更新实例

以下命令用于在宿主机通过 CLI 统一更新核心、模块与适配器：

```sh
akaribot module update --all
```

说明：

- 在会话中执行 <CommandInline command="update" /> 会调用 `akaribot module update --defer-runtime`，仅下载安装包并同步配置，代码生效与数据库迁移延后至执行 <CommandInline command="restart" /> 时完成。
- 在宿主机直接更新时，若涉及底层数据结构变更，请先停止实例并备份数据库与配置目录。CLI 本身按 `uv tool` 标准方式更新。

## 贡献与许可

### 报告问题与贡献

- 提交 Issue 前请先检索同类记录。缺陷报告请附带简要描述、复现步骤、预期结果、实际表现与日志。功能建议请说明应用场景与思路，模板参见 [CONTRIBUTING.md](https://github.com/Teahouse-Studios/akari-bot/blob/master/CONTRIBUTING.md)。
- 代码贡献请 Fork 仓库并创建英文分支（新功能 `dev/`，修复 `fix/`），提交前需要通过 Ruff、注释检查、边界检查与版本一致性检查，具体命令参见[开发流程](development-workflow.md)。
- 多语言翻译通过 Weblate 提交，简体中文以外的翻译讨论请勿提交至 GitHub Issue。

<NoticeBox type="warning" title="安全问题不要公开">

涉及安全漏洞与敏感信息的缺陷不得提交至公开 Issue 或公开讨论区，请通过 `SECURITY.md` 中列出的私密沟通渠道联系维护团队。

</NoticeBox>

### 许可证

不同组件采用各自对应的许可协议，具体条款以各成员包 `pyproject.toml` 与 `LICENSE` 文件为准。各部分许可协议如下：

- `core`、官方内置模块与平台适配器：AGPL-3.0-only
- 字体资产：OFL-1.1
- 品牌视觉资产：专有商业授权
- `akari-bot-html2text`：GPL-3.0

分发衍生版本时必须遵守对应协议。AGPL-3.0 要求向网络服务终端用户公开完整源代码。

## 相关文档

- 核心文档总入口，参见[核心运行时](index.md)。
- 开发环境与提交流程，参见[开发流程](development-workflow.md)。
- 权限分层与授权命令，参见[权限](permissions.md)。
