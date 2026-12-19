# 陷阱

本文记录开发与维护过程中必须遵守的已知陷阱与约束，修改相关代码时请勿回退。

## 测试框架

- `akaribot/testing/__init__.py` 不得静态导入 `.tester`，否则会间接引入 core，使合并日志目录在隔离环境变量就位之前被固定至仓库 `data/`。公开名称按需解析。
- 按需加载的公开接口中不得引入同名辅助名称，`from typing import Any` 会通过 `from akaribot.testing import Any` 遮蔽框架自身的 `Any` 匹配器（辅助名称一律以下划线开头）。
- 根目录 `bot.py` 与 `tester.py` 兼容实现使用 `sys.modules` 模块别名，禁止逐个名称重新导出。若逐个重新导出，用例对模块级变量的赋值仅作用于兼容模块自身，原模块中的函数无法读取更新后的值。

## 配置

- `CFGManager.load()` 扫描 `config/*.toml` 与 `config/global/*.global.toml|.global.json`，因此适配器实例配置必须保存在扁平路径（`config/<表名>.toml`）中。放在 `config/adapters/` 下的配置表对 core 不可见。
- `config set` 命令需要按模板声明的类型执行类型转换，否则布尔项会被保存为字符串 `"true"`。实例配置表名（`bot_telegram-alt`）由基础配置表（`bot_telegram`）生成，查询声明时必须按前缀匹配。

## CLI 与打包

- Nuitka 打包后 `sys.executable` 指向二进制文件自身，CLI 包内禁止使用它启动实例进程（B11 检查），解释器一律通过 `akaribot.cli.instance.system_python()` 获取。
- 使用 `--include-data-dir` 扫描目录时会跳过 `.exe`、`.dll` 等后缀，打包内置的可执行文件必须改用 `--include-data-files` 明确声明。遗漏声明时构建仍会继续，仅在日志中记录告警。

## TUI

- 在 Textual 界面中，页面自有方法与属性不得与基类成员同名（例如 `_render`、`offset`）。覆盖 `Widget._render()` 会导致容器视图（visual）变为 `None`。
- 切换页面后必须将焦点切换至该页，否则该页的快捷键不会生效。
- 隐藏页面应跳过定时轮询。

## i18n

- `i18n.t()` 的占位符名称不得与形参同名，例如 `${key}` 配合 `t(key=…)` 会抛出 `TypeError: t() got multiple values for argument 'key'`。占位符与实参一律使用有具体含义的名称（`${field}` / `field=`），修改键名后请核对调用处的关键字参数与模板占位符是否一致。

## 资产与依赖

- 品牌资产（立绘、标志、制作人员名单）是画师提供的原件，禁止为压缩体积重新编码。它们随 `akari-bot-assets-brand` 安装，该包属于 core 的 `full` 可选依赖组（extra）。该包未安装时由使用方平稳回退处理。
- `uv.lock` 是唯一来源。工作区覆盖会忽略内部版本约束，仅在从 wheel 安装时才会由依赖解析器校验该约束（通过 `.agents/scripts/clean_room_check.py` 执行）。
