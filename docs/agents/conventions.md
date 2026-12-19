# 项目约定

文档、注释、文案与界面层共用以下约定。命令与提交细则参见 `packages/akari-bot-core/akaribot/core/docs/development-workflow.md`。

## 仅描述当前状态

- 文档、注释和配置说明仅描述当前状态。避免使用“原本是 X，现在改为 Y”“已迁移到 Z”“不再使用 W”等对照式表述，直接陈述当下的事实与约束。
- 变更历史由 git 记录。需要解释设计取舍时，直接说明当前设计的原因。
- 兼容迁移逻辑（旧配置表名、数据库升级路径、退役客户端迁移）属于当前行为，保留并注明适用范围。标注 API 已弃用同样属于陈述当前状态。

## 注释

- 含义清楚的代码省略注释。注释解释“为什么”，仅在涉及易误解的边界、特殊兼容、复杂算法或特定业务规则时编写。
- 连续行注释不超过 3 行，单条不超过 120 个字符。写不下时抽取为独立函数或移到文档页。
- 使用正式书面语，禁止口语化表达、语气词、感叹号或调侃。
- 非公开 API 的模块、类、函数省略 docstring。公开 API 的 docstring 仅说明用途、参数与返回值，避免复述签名已表达的信息。

## 文档

- 文档面向技术用户与维护者，聚焦接口与用法层面，覆盖功能概述、基本使用步骤和接口实现。

## 包文档与文档站点

### 目录与入口

- 每个成员包的导入包目录下包含 `docs/`，`docs/config/global/docs.global.toml` 声明标题、简介与排序，`docs/config/docs.toml` 可覆盖默认值。Markdown 页面仅记录当前行为。
- 在 `pyproject.toml` 的 `[project.entry-points."akaribot.docs"]` 中声明 `<key> = "<import path>"`。第三方包按同一方式接入，目录仅包含已安装的包。

### 命令、主题与配置

- `akaribot docs` 提供文档列表、构建、主题同步、预览、部署与清理等子命令（完整清单参见 `packages/akari-bot-cli/akaribot/cli/docs/docs-engine.md`）。生成产物位于实例 `cache/docs/`，构建与部署记录位于 `.docs/state.json`。
- 文档工具链要求由主题清单确定。内置主题与 `akari-bot-docs-template` 各自在 `docs-theme.json` 中声明 Node.js 与 VitePress 版本范围。
- 站点配置位于实例根目录 `docs.toml`，主题由 `[theme].source` 选择。外部主题仅通过根目录 `docs-theme.json` 声明主题目录、依赖、VitePress 与 Node.js 版本要求及生成配置选项，由引擎静态读取。
- 当前仓库的主题是 `vendor/akari-bot-docs-template` 子模块（submodule），克隆后必须初始化该子模块。部署密钥仅从环境变量读取，配置、日志与状态文件中不留敏感信息。

### 语言与组件

- 文档仅使用简体中文。命令、配置字段与默认值以源码为准。跨包链接可填写源码相对路径，生成器会转换为站点 URL。
- 模块页的属性卡来自 `docs/config/global/docs.global.toml` 的 `[[meta.modules]]`，由生成器自动注入。`ModuleMeta`、`NoticeBox`、`CommandUsage` 组件的正式位置是 `akari-bot-docs-template`，内置主题保留同名回退实现。正文仍以 Markdown 为主。
- 可由源码唯一确定的内容（例如命令选项、配置字段与适配器能力）交由构建阶段组件渲染，正文仅保留解释与适用条件。判定标准、数据通道与组件清单参见 `docs/agents/generated-content.md`。

## i18n 与本地化

- **固定文案**：面向用户的固定文案必须使用 `I18NContext("key", **参数)`，且仅写入所属包的 `locales/zh_cn.json`。插值语法为 `${name}`，占位符名称不得与 `t()` 的形参同名。
- **语言范围**：本地化文本仅使用简体中文。除用户明确要求处理翻译或 Weblate 同步结果外，禁止创建、修改、删除或补充包内 `locales/` 下 `zh_cn.json` 以外的语言 JSON 文件。
- **自动翻译**：其他语言由 Weblate bot 自动提交，即使缺少新增键也不得复制简体中文或自行翻译。`assets/config_store/<语言>/` 由配置模板生成，非 `zh_cn` 版本同样交由自动化流程生成。
- **配置项注释**：新增配置字段必须在模板类中声明（`akaribot/core/config/decorator.py` 的 `@on_base_config` / `@on_config` / `@on_bot_config` / `@on_module_config`），同时在模板所属包的 `zh_cn.json` 中补充 `config.comments.<表名>.<字段名>`。
- **配置表命名**：表名随装饰器而定，包括 `config`、`secret`、`bot_<平台>` 与 `module_<模块>`，`secret=True` 时附加 `_secret` 后缀。配置项注释视作文档，仅描述用途。

## TUI 键位与交互

- **危险操作**：破坏性操作不使用单字母键，必须弹出模态确认框。删除、移除、清空数据等操作使用 `ctrl+<字母>` 或专用字母键（卸载使用 `u`）。清空实例数据、重建实例虚拟环境（venv）、迁移旧项目等不可逆操作，额外要求手动输入确认或“先试运行”。
- **单字母键**：仅留给浏览与无副作用的切换（`r` 刷新、`/` 搜索、`space` 选择等）。带副作用的单字母键必须先弹出确认框。
- **确认与防抖**：确认操作一律弹出模态框，禁用状态栏“再按一次 X 确认”，避免双击或按键重复误触，同时完整展示即将修改的内容。弹出前通过 `_compat.PendingConfirm.accept(key)` 校验，防抖间隔内忽略连续触发，避免叠加 2 层模态框。切换页面、刷新、更换选中项时调用页面的 `reset_pending()` 重置状态。
- **页脚与键位语法**：页脚仅显示高频快捷键，低频与危险操作在 `compat.bindings()` 中将四元组第 4 项设为 `False` 隐藏，转为通过按钮或页内提示展示，80 列宽度下页脚不得溢出。键位遵循统一语法（参见 `akaribot/cli/tui/README.md` 的“键位语法”），相同含义的操作在各页面共用同一个键。
- **按钮与菜单**：按钮文字通过 `compat.key_hint()` 附带快捷键提示。低频操作归入 `m` 菜单，保持按钮栏精简。

## CLI 与 TUI 的分工

- **写入操作**：一律通过 `akaribot <子命令>` 子进程执行，界面使用已有的 `--yes` 自动确认。CLI 是唯一的写入入口，参数解析、校验与确认逻辑统一由命令层维护，避免进程内直接写入绕过前置校验。
- **读取操作**：不含业务判断的本机状态（注册表、锁文件、日志文件、`akaribot.toml`）允许进程内直接读取。需要 core 参与判断的读取（配置 schema、数据项、模块清单、环境检查）一律通过子进程执行。
- **功能对齐**：界面不得提供 CLI 未支持的功能。新增界面功能前先确认对应 CLI 命令，缺少时先补齐命令。日志页的解析规则因此定义在 `akaribot/cli/logs.py`，供界面直接复用。

## 代码风格与其他约束

- **Ruff**：行宽 120、双引号，忽略 E402、F405、F403、E741、E721。
- **中文排版**：中英文之间留空格，使用全角标点，称呼用户为“你”，机器人自称为“机器人”（禁用“我”），第三人称使用“它”。
- **命令前缀**：默认命令前缀为 `~` 或 `～`。
- **时间接口**：获取时间统一使用 `akaribot.core.utils.timezone` 或 `SessionInfo.now()`、`today()`，业务代码不得直接使用 `datetime.datetime.now()`、`date.today()`、`time.localtime()`。面向用户展示使用 `msg.format_time()` 或 `FormattedTime`。
- **注释检查**：检查脚本会拦截装饰性分隔注释、连续 3 行以上的行注释块、对照式表述、中文中的半角标点，以及中英文之间缺失的空格。
