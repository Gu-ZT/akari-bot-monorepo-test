# 颜色名称表

本文整理了 `color` 命令可以识别的全部颜色名称及其色值。命令用法参见[颜色信息](index.md)，安装步骤参见[安装与开发](development.md)。

此命令支持以下输入形式：

- CSS 颜色名称，例如 `rebeccapurple`、`cornflowerblue`。
- Material Design 颜色名称，例如 `red-500`、`bluegrey-200`。
- 十六进制颜色代码，例如 `#ff0000`、`#f00`。
- RGB 颜色代码，例如 `rgb(255, 0, 0)`。
- HSL 颜色代码，例如 `hsl(0, 100%, 50%)`。

未提供参数时，此命令会随机选取一种颜色。

颜色名称区分大小写，输入的名称必须与表中的拼写完全一致。十六进制颜色代码中的英文字母不区分大小写。

## CSS 颜色

下表共 <DocMetric name="color.css" /> 个名称，按名称的字母顺序排列。同一色值的别名（例如 `aqua` 与 `cyan`）分别列出。

<FactList source="color.css" />

## Material Design 颜色

下表共 <DocMetric name="color.material" /> 个名称，按色系分组，同一色系内按色阶排列。`black` 与 `white` 无色阶编号。

<FactList source="color.material" />

## 说明

- 此命令在 2 张颜色名称表中分别检索，返回结果各自占用 1 个字段。2 张表中均包含的 `black` 与 `white` 色值完全相同。
- 表中收录的全部颜色名称均可直接作为参数输入。颜色名称仅支持精确匹配，传入未收录的名称时会返回错误提示。
- 传入色值时，此命令按 RGB 欧氏距离计算并匹配最接近的颜色名称。
- 输入色值与表中预定义色值完全一致时，颜色名称字段的标题显示为“CSS 颜色名称”或“Material Design 颜色名称”。
- 未找到完全匹配的色值时，颜色名称字段的标题显示为“最相似的 CSS 颜色名称”或“最相似的 Material Design 颜色名称”。
