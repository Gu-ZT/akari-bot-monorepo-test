# 脚手架模板

该目录作为 `akaribot new module` 与 `akaribot new adapter` 的渲染输入。2 个子命令分别读取 `module/` 与 `adapter/` 模板目录，使用交互问答结果替换占位符后生成包目录。

模板语法由 `.agents/scripts/render_templates.py` 校验。该脚本使用样例值渲染全部 `.j2` 模板，检查生成产物是否为有效的 Python、JSON 或 TOML。

模板带有 `.j2` 后缀，`ruff` 与其他检查工具默认跳过此类文件，因此修改模板后必须运行该脚本检查语法：

```sh
.venv/bin/python .agents/scripts/render_templates.py
```

## 占位符

占位符写作 `[@name@]`，可以安全出现在文件名与正文中，原因如下：

- Windows 禁止文件名包含 `<` 与 `>`，因此不用尖括号。
- Jinja2 将 `[@name@]` 作为纯文本保留，跳过表达式求值。

| 占位符 | 取值 |
| --- | --- |
| `[@module_name@]` | 模块名称，必须匹配 `[a-z0-9_]+`。同时用作 `module()` 注册名称、locale 键前缀、数据表名前缀、目录名与 entry point 名称 |
| `[@module_class@]` | 模块名称的大驼峰形式。生成器按 `_` 分段、逐段首字母大写后拼接，如 `twenty_four` 变为 `TwentyFour`，用于数据库模型的数据类名（`[@module_class@]Data`） |
| `[@module_desc@]` | 模块的一句话说明，写入 `module()` 的 `desc` 与 `locales/zh_cn.json` 的 `[@module_name@].help.desc` |
| `[@author@]` | 作者名称，写入 `pyproject.toml` 的 `authors`。模块作者统一由该字段提供，`module()` 不接受 `developers` 参数 |
| `[@license@]` | 许可证标识，写入 `pyproject.toml` 的 `license` |

模块名称限制为 `[a-z0-9_]+` 的原因如下：

- 多实例的 `client_name` 以 `-` 作分隔符，适配器与模块的 entry point 名称不得包含 `-`。
- TOML 未加引号的键名不支持 `-`。

## 渲染约定

生成器分 2 步处理，顺序不可颠倒：

1. **路径替换**：复制目录树时，将路径中的 `[@name@]` 替换为实际取值，生成 `akaribot/modules/<模块名称>/`。
2. **内容渲染**：先使用 Jinja2 渲染文件内容，再执行一次 `[@name@]` 明文替换，最后执行一次 `html.unescape`。

第二步的顺序与转义有 2 项原因：

- 占位符替换必须放在 Jinja2 渲染之后。若将 `[@module_name@]` 注册为 Jinja2 变量，命令模板 `"{{I18N:[@module_name@].help.echo}}"` 中的 `{{` 会被视为表达式起始符，直接触发模板语法错误。
- 命令模板中的 `{{I18N:key}}` 标记属于纯文本，但 Jinja2 会尝试解析 `{{`。模板将其写为 HTML 实体 `&#123;&#123;I18N:...&#125;&#125;`，渲染后通过 `html.unescape` 还原，避免引入 `jinja2.ext.i18n` 扩展或 `raw` 标签。

```python
environment = Environment(loader=FileSystemLoader(TEMPLATE_ROOT), undefined=StrictUndefined)
rendered = environment.get_template(name).render()
rendered = html.unescape(re.sub(r"\[@([a-z_]+)@\]", lambda m: values[m.group(1)], rendered))
```

## 目录结构

```text
module/
  .github/workflows/publish.yml
  pyproject.toml.j2
  manifest.toml.j2
  README.md.j2
  akaribot/modules/[@module_name@]/
    __init__.py.j2
    config.py.j2
    manifest.toml.j2
    database/__init__.py.j2
    database/models.py.j2
    migrations/__init__.py.j2
    migrations/0001_initial.py.j2
    locales/zh_cn.json.j2
    assets/.gitkeep
  tests/test_[@module_name@].py.j2

adapter/
  pyproject.toml.j2
  README.md.j2
  TEMPLATE.md
  selfcheck.py
  akaribot/adapters/[@module_name@]/
    __init__.py.j2
    bot.py.j2
    config.py.j2
    context.py.j2
    features.py.j2
    info.py.j2
    manifest.toml.j2
    locales/zh_cn.json.j2
```

`assets/.gitkeep` 与 `database/__init__.py.j2` 使空目录能够纳入版本库，同时向模块开发者说明目录用途。`.gitkeep` 随模块安装包分发。

生成后的目录与 `packages/modules/akari-bot-module-<模块名称>/` 结构一致，可直接执行 `akaribot module add -e .`。

## 约定

1. 生成的 `locales/zh_cn.json` 仅包含简体中文，其余语言由 Weblate 自动提交，生成器不写入其他语言文件。
2. 生成的代码统一采用 `from akaribot.core.api import ...`，仅通过公开接口访问核心能力。
3. `config.py` 中的字段名称以模块名称作前缀，配置注释保存在 `locales/zh_cn.json` 的 `config.comments.module_[@module_name@].<字段名称>` 中。
4. 数据表名以 `module_[@module_name@]_` 作前缀，禁止包含 `-`。
5. 模块不需要数据库或配置文件时，生成器按交互选项跳过对应文件与 `manifest.toml` 字段，避免生成空文件。
6. 脚手架生成的 `module()` 省略 `doc` 参数，框架在运行时通过检测模块包内是否存在 `docs/index.md` 自动判断模块是否有在线文档。
