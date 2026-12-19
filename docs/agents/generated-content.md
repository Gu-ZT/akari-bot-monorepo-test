# 文档内容的自动生成

命令选项、配置字段、适配器能力等可由源码唯一确定的内容，在构建阶段采集并通过组件渲染，避免手写副本与代码脱节。

## 判定标准

按唯一来源的位置将文档内容分为 3 类。

| 类别 | 特征 | 处理方式 |
| --- | --- | --- |
| 可计算 | 取值在源码或元数据内有唯一答案 | 构建阶段采集，组件渲染 |
| 半自动 | 主体是清单，附带少量人工说明 | 清单部分使用组件，说明部分保持手写 |
| 手写 | 解释设计、流程、取舍与边界 | 保持手写 |

无需理解设计意图即可从源码得出的归入可计算，需要解释原因与取舍的归入手写。

## 现有通道

采集工作由 2 个进程分工完成。core 进程能访问全部已安装包，负责读取包内文件。CLI 进程持有命令树，负责自省命令。

```text
core 的 docs 目录 ─┐
                   ├→ catalog JSON → themeConfig.akari.generated → 组件
CLI 命令自省 ──────┘
```

`themeConfig.akari.generated` 的顶层字段：

- `packages[key].facts`：包级静态结构化数据。
  - `config`（配置表与字段）、`features`（适配器能力）与 `features_dynamic`（运行时动态能力键，排除在矩阵渲染之外）。
  - `manifest`（`owned_tables`、`provides_modules`、`config_table`、`requires_core_api`）与 `aliases`（模块别名）。
  - 核心包、资源包与颜色包还包含 `core_enums`、`brand_catalog` 与 `color_catalog`。
- `summary`：全站包汇总统计与按分组归类的目录清单（包含多模块包的子模块列表）。
- `metrics`：全局计数（`packages`、`modules`、`builtin_modules`、`adapters`、`assets`、`cli_commands`、`languages`、`pages`）与全部点分源码统计指标。
- `facts`：按固定 `source_id` 索引的结构化数据表，供 `<FactList>` 渲染。
- `cli[commandPath]`：命令的 `usage`、`summary`、`arguments` 与 `options`。
- `labels`：组件内的文字，键以 `gen_` 开头。

采集失败时跳过对应数据并记录构建告警，站点继续构建。组件在数据缺失时显示提示。

## 组件

| 内容 | 组件或片段 | 数据来源 |
| --- | --- | --- |
| 命令用法与选项 | `<CliCommandOptions command="module add" />` | Typer 应用（最多自省 3 级子命令） |
| CLI 命令组与子命令清单 | `<CliCommandList group="docs" />` | `docs_engine/facts.py` 与命令树自省 |
| 配置表位置与多实例说明 | `<ModuleConfig table="bot_discord" secret instance="discord" />` | 组件参数与 `defaults.toml` 的 `gen_config_*` 文案 |
| 配置表与字段 | `<ModuleConfigFields table="module_ai" />` | `config.py`（或 `config/*.py`）与 `locales/zh_cn.json` 注释 |
| 模块数据表与别名 | `<ModuleData />`、`<ModuleAlias />` | 省略参数时在构建阶段从 `facts.manifest.owned_tables` 与 `facts.aliases` 自动补齐 |
| 适配器能力矩阵 | `<AdapterCapabilities adapter="discord" />` | `features.py` |
| 包清单与多模块清单 | `<PackageCatalog group="module" categorized />` | `DocCatalog` 与 `facts.manifest.provides_modules` |
| 内联实时统计数字 | `<DocMetric name="modules" />` | `generated.metrics`（全局指标与点分指标） |
| 源码静态结构化数据表 | `<FactList source="core.hook_points" />` | `generated.facts`（各固定 `source_id`） |
| 包依赖 | `<PackageDependencies package="akaribot.core" />` | 包元数据 |
| 支持语言 | `<SupportedLanguages />` | core 语言清单 |
| 公开接口清单 | `<ApiCatalog />` | `__all__` |
| 机器人对话示例（构建阶段 i18n） | `<ChatExample scope="qq.group" :messages="[...]" />` | `docs_engine/chat_i18n.py` 按各成员包与 core 的 `locales/*.json` 及 `locales/terms/*.json` 在构建阶段展开 |
| 行内会话命令前缀（构建阶段展开） | `<CommandInline command="module enable <模块名称>" />` | `docs_engine/command_inline.py` 读取 `site.command_prefix` 或核心配置 `[config].command_prefix` 首项，无可用前缀时回退至 `~` |
| 跨页固定说明块 | `<!-- @include: @/_snippets/adapter-proxy.md -->` | `docs_engine/snippets/*.md` |

供 `<FactList>` 与 `<DocMetric>` 共用的固定 `source_id`：

- **core**：`core.hook_points`、`core.exit_codes`、`core.message_elements`、`core.permission_levels`、`core.platform_permissions`、`core.ke_codes`、`core.parser_errors`。
- **cli 与 tui**：`cli.env_vars`、`cli.exit_codes`、`tui.pages`、`tui.global_bindings`、`tui.key_syntax`。
- **brand 与 color**：`brand.expressions`、`brand.scenes`、`brand.slots`、`color.css`、`color.material`。

### 边界与文案规则

- **使用范围**：Vue 组件仅适用于 VitePress 构建的包文档（`packages/**/docs/**/*.md`）。仓库根目录文档与内部 `README.md` 禁止插入 Vue 标签，改用概括描述并指向对应包文档或 CLI 命令。
- **静态解析**：采集器仅通过 AST 与 TOML 静态解析提取配置表、字段与源码中的结构化数据，无需加载目标包。
- **字段说明来源**：读取自 `locales/zh_cn.json` 的 `config.comments.<表>.<字段>`（适配器公开表的 `enable` 缺失包内条目时回退读取 core 的 `config.comments.bot.enable`）。注释缺失时该列留空，文档中不手动补写。
- **组件文案位置**：存放在 `packages/akari-bot-cli/akaribot/cli/docs_engine/defaults.toml` 的 `[labels]` 中，键以 `gen_` 开头，构建阶段按当前语言复制至 `generated.labels`。
- **读取与覆盖**：组件通过 `label("gen_missing_config", { table })` 获取文案并替换 `{name}`。实例可在 `docs.toml` 的 `[labels]` 中覆盖同名键。
- **缺失行为**：文案缺失时渲染空字符串，避免备用文字掩盖构建问题。修改文案仅需修改 `defaults.toml`，2 套主题共用相同键名。
- **2 套主题同步**（修改一处时同步另一处，文字均由各自 `generated.ts` 的 `useGeneratedLabels()` 读取）：
  - 外部模板既有组件位于 `vendor/akari-bot-docs-template/docs/.vitepress/theme/components/content/`。新增生成组件由 `docs_engine/footer/site-entry.ts` 在构建阶段统一注册至外部主题，无需修改子模块仓库。
  - 内置回退主题组件位于 `packages/akari-bot-cli/akaribot/cli/docs_engine/template/theme/components/`，由 `template/theme/index.ts` 注册。

### 实现与测试位置

- **采集模块**：`packages/akari-bot-core/akaribot/core/entrypoints/doc_facts.py` 与 `packages/akari-bot-cli/akaribot/cli/docs_engine/facts.py`。
- **构建阶段 `<ChatExample>` i18n**：`packages/akari-bot-cli/akaribot/cli/docs_engine/chat_i18n.py`（由 `generator.py` 在 `_copy_package()` 中调用，`builder.py` 与 `dev.py` 同步纳入 `locales/` 校验与热监听）。
- **构建阶段 `<CommandInline>` 前缀替换**：`packages/akari-bot-cli/akaribot/cli/docs_engine/command_inline.py`（由 `generator.py` 在 `_copy_package()` 中调用，`builder.py` 与 `dev.py` 同步纳入 `command_prefix` 校验与核心配置监听）。
- **写入点**：`generator.py` 的 `_generated_facts` 与 `_attach_generated`。
- **测试**：`packages/akari-bot-core/tests/test_doc_facts.py`、`packages/akari-bot-cli/tests/test_docs_chat_i18n.py`、`packages/akari-bot-cli/tests/test_docs_command_inline.py`、`packages/akari-bot-cli/tests/test_docs_facts.py` 与 `packages/akari-bot-cli/tests/test_docs_generator.py`。

## 新增一类生成内容

1. **确认来源**：能在包内文件中静态读取的，交由 core 采集。仅 CLI 进程持有的，在 `docs_engine/facts.py` 中采集。
2. **定义结构**：字段名称与源码保持一致，直接输出原始数据，展示加工交给前端组件。
3. **补充测试**：在采集模块测试中覆盖正常结构与解析失败场景。
4. **缺数据提示**：组件缺少数据时提供操作提示，例如运行 `akaribot docs build`。
5. **注册文案键**：在 `defaults.toml` 的 `[labels]` 中添加 `gen_` 开头的键，组件仅通过键读取文案。
6. **移除副本**：删掉文档中的手写副本，避免 2 处并存导致内容失真。

## 不适合自动生成

- **取舍与边界说明**：源码体现结果，无法交代原因。
- **上游副本与许可证正文**：以原文件为准，改动会破坏同源性。
- **版本号与包数量**：正文仅指向 `pyproject.toml` 或清单页，不写具体数值。
- **运行中配置值与占位符状态**：实例配置随时变化，文档仅描述格式。

## 维护流程

修改源码后重新构建站点，组件随之更新。评审文档时聚焦概念、流程与边界，可计算内容由构建阶段保证与源码一致。

生成结果异常时查看构建告警，告警会附带包名与失败原因（例如源码语法错误或语言文件解析失败）。
