# 颜色名称表

本文列出 `color` 命令收录的全部颜色名称与色值。完整输入格式和命令示例参见[颜色信息](index.md)，安装说明参见[安装与开发](development.md)。

表中所有名称均区分大小写，输入时需与拼写完全一致。传入色值时，命令会按 RGB 欧氏距离在以下 2 张表中分别匹配最接近的名称。

## CSS 颜色

共 <DocMetric name="color.css" /> 个名称，按字母序排列。同一色值的别名（例如 `aqua` 与 `cyan`）各自独立列出。

<FactList source="color.css" />

## Material Design 颜色

共 <DocMetric name="color.material" /> 个名称，按色系分组、色阶排序。`black` 与 `white` 无色阶编号。

<FactList source="color.material" />

## 匹配说明

- 命令会分别检索 CSS 与 Material Design 2 张表，结果各占 1 个字段。2 张表均收录了 `black` 与 `white`，色值一致。
- 名称仅支持精确匹配，传入表外名称会返回错误提示。
- 输入色值完全命中某项时，字段标题显示为“CSS 颜色名称”或“Material Design 颜色名称”。未完全命中时，显示为“最相似的 CSS 颜色名称”或“最相似的 Material Design 颜色名称”。
