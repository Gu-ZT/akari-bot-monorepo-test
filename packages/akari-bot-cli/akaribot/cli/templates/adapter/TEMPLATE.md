# 适配器脚手架模板

该目录作为 `akaribot new adapter` 的渲染输入，占位符沿用 `templates/module/` 定义的 5 个名称：

| 占位符 | 取值 |
| --- | --- |
| `[@module_name@]` | 适配器名称，必须匹配 `[a-z0-9_]+`。同时用作目录名、包名后缀、entry point 名称、`on_bot_config()` 的平台名称与 locale 键前缀 |
| `[@module_class@]` | 适配器名称的大驼峰形式，用作 `ContextManager` 与配置类的类名前缀 |
| `[@module_desc@]` | 适配器的一句话说明 |
| `[@author@]` | 作者名称 |
| `[@license@]` | 许可证标识 |

该目录沿用 `templates/module/` 的 5 个占位符名称，`.agents/scripts/render_templates.py` 的样例渲染无需修改即可覆盖。

该脚本仅识别这 5 个占位符名称，其余取值通过 Jinja2 变量传入并带有 `default` 过滤器，样例渲染不会因缺少字段而失败。

## 目录与正文的分工

- **路径**：`akaribot/adapters/[@module_name@]/` 的目录名在复制时替换。
- **正文**：Jinja2 变量负责能力清单、配置字段等结构化取值，占位符负责名称与文案。

## 维护工具

生成器会跳过 `TEMPLATE.md` 与 `selfcheck.py`，两者仅保留在仓库模板目录中。修改模板后请运行以下命令执行自检：

```sh
.venv/bin/python packages/akari-bot-cli/akaribot/cli/templates/adapter/selfcheck.py <生成目录>
```

该脚本会对目标目录下的每个 `akari-bot-adapter-*` 包依次执行以下检查：

- 运行 `ruff check` 与 `ruff format`（分别按仓库配置与 `ruff` 默认配置执行一次）。
- 使用 `tomllib` 校验 TOML 文件解析。
- 核对 entry point 名称与 core 版本约束。
- 运行导入边界检查。
