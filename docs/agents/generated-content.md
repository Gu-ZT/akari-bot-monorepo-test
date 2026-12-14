# 文档内容的自动生成

文档中有一类内容能被源码唯一确定，例如命令选项、配置字段、适配器能力。这类内容在构建阶段计算并通过组件渲染，手写副本会与代码不一致。本文说明判定标准、现有通道、组件用法与边界。

## 判定标准

按唯一来源的位置将文档内容分为三类。

| 类别 | 特征 | 处理方式 |
| --- | --- | --- |
| 可计算 | 取值在源码或元数据内有唯一答案 | 构建阶段采集，组件渲染 |
| 半自动 | 主体是清单，附带少量人工说明 | 清单部分使用组件，说明部分保持手写 |
| 手写 | 解释设计、流程、取舍与边界 | 保持手写 |

判断时检查仅读取源码能否得出唯一答案。能写出唯一答案的归入可计算，需要理解意图才能写出的归入手写。

## 现有通道

采集工作由两个进程分工完成。core 进程能访问全部已安装包，负责读取包内文件。CLI 进程持有命令树，负责自省命令。

```text
core 的 docs 目录 ─┐
                   ├→ catalog JSON → themeConfig.akari.generated → 组件
CLI 命令自省 ──────┘
```

`themeConfig.akari.generated` 的结构：

- `packages[key].facts.config`：配置表数组，每项包含 `table`、`file`、`secret` 与 `fields`。
- `packages[key].facts.features`：适配器能力，键为 `Features` 的字段名称，值为布尔值。
- `packages[key].facts.features_dynamic`：取值来自运行时配置的能力键，仅在存在时出现，不参与矩阵渲染。
- `cli[commandPath]`：命令的 `usage`、`summary`、`arguments` 与 `options`。
- `labels`：组件内的文字，键以 `gen_` 开头。

采集失败时跳过对应数据，并记录构建 warning，站点继续正常构建。组件在数据缺失时显示提示。

## 组件

| 内容 | 组件或片段 | 数据来源 |
| --- | --- | --- |
| 命令用法与选项 | `<CliCommandOptions command="module add" />` | Typer 应用（最多自省三级子命令） |
| 配置表位置与多实例说明 | `<ModuleConfig table="bot_discord" secret instance="discord" />` | 组件参数与 `defaults.toml` 的 `gen_config_*` 文案 |
| 配置表与字段 | `<ModuleConfigFields table="module_ai" />` | `config.py`（或 `config/*.py`）与 locale 注释 |
| 适配器能力矩阵 | `<AdapterCapabilities adapter="discord" />` | `features.py` |
| 包依赖 | `<PackageDependencies package="akaribot.core" />` | 包元数据 |
| 支持语言 | `<SupportedLanguages />` | core 语言清单 |
| 公开接口清单 | `<ApiCatalog />` | `__all__` |
| 跨页固定说明块 | `<!-- @include: @/_snippets/adapter-proxy.md -->` | `docs_engine/snippets/*.md` |

采集器通过 AST 解析提取配置表与字段，不导入目标包，因此构建阶段不会触发配置读取与网络访问。

字段说明取自 `locales/zh_cn.json` 的 `config.comments.<表>.<字段>`（适配器公开表的 `enable` 缺失包内条目时回退读取 core 的 `config.comments.bot.enable`）。注释缺失时该列为空，不在文档中补充。

组件不固定写入显示文字，文案统一按以下规则管理：

- **文案位置**：存放在 `packages/akari-bot-cli/akaribot/cli/docs_engine/defaults.toml` 的 `[labels]`，键以 `gen_` 开头，构建阶段按当前语言复制至 `generated.labels`。
- **读取与覆盖**：组件通过 `label("gen_missing_config", { table })` 获取文案并替换 `{name}`。实例可在 `docs.toml` 的 `[labels]` 覆盖同名键。
- **缺失行为**：文案缺失时渲染空字符串，不用备用文字掩盖构建问题。修改文案时仅修改 `defaults.toml`，两套主题共用同一组键。
- **双端实现**（修改一处时必须同步另一处，文字均由各自 `generated.ts` 的 `useGeneratedLabels()` 读取）：
  - 外部模板：`vendor/akari-bot-docs-template/docs/.vitepress/theme/components/content/`（通过 `useAkariConfig()` 读取）
  - 内置回退主题：`packages/akari-bot-cli/akaribot/cli/docs_engine/template/theme/components/`（通过 `useData().site.value.themeConfig.akari` 读取）

采集端与测试文件位置：

- **采集端**：`packages/akari-bot-core/akaribot/core/entrypoints/doc_facts.py` 与 `packages/akari-bot-cli/akaribot/cli/docs_engine/facts.py`。
- **写入点**：`generator.py` 的 `_generated_facts` 与 `_attach_generated`。
- **测试**：`packages/akari-bot-core/tests/test_doc_facts.py`、`packages/akari-bot-cli/tests/test_docs_facts.py` 与 `packages/akari-bot-cli/tests/test_docs_generator.py`。

## 新增一类生成内容

1. 确认内容的来源位置。能在包内文件中静态读取时，交由 core 采集。仅 CLI 进程持有该内容时，在 `docs_engine/facts.py` 中采集。
2. 定义最小结构，字段名称与源码一致，不加工展示层内容。
3. 在采集端补充测试用例，覆盖正常结构与解析失败。
4. 组件缺少数据时提供可执行的提示，例如运行 `akaribot docs build`。
5. 在 `defaults.toml` 的 `[labels]` 中添加以 `gen_` 开头的文案键，组件仅通过键获取文案。
6. 移除文档中的手写副本，避免两处并存导致内容不一致。

## 不适合自动生成

- 解释取舍与边界的段落。源码仅能体现结果，无法说明原因。
- 上游副本与许可证正文。这些内容以原文件为准，改动会破坏同源性。
- 版本号与包数量。正文仅指向 `pyproject.toml` 或清单页，不填写具体值。
- 运行中的配置值与占位符状态。实例配置随时变化，文档仅描述格式。

## 维护流程

修改源码后重新构建站点，组件随之更新。评审文档时仅审查概念、流程与边界，无需逐项核对可计算内容。

生成结果异常时先查看构建 warning。warning 会附带包名与失败原因，例如源码语法错误或 locale 文件解析失败。
