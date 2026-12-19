# 3dsdb

此模块可以在 Nintendo 3DS 应用清单中按名称或 Title ID 搜索应用信息，返回应用名称、应用唯一标识（UID）、Title ID、版本、大小、产品编号与发行商信息。

## 命令

### `3dsdb`

<CommandUsage usage="3dsdb <keywords>" :params="['keywords=应用名称或 Title ID']" permission="public" />

此命令用于在 3DS 应用清单中按关键词搜索应用信息。

说明：

- 关键词全部为数字时，按 `TitleID` 匹配子串。
- 关键词包含非数字字符时，按应用名称匹配子串（不区分大小写）。
- 清单覆盖日版、台版、韩版、美版与欧版，匹配的条目按字段逐行展示。
- 每次最多输出 10 条结果。达到上限时，机器人会在结果末尾提示你提供更具体的关键词以缩小搜索范围。
- 未匹配到任何结果时，返回未找到结果的提示。

每个条目包含 `Name`、`UID`、`TitleID`、`Version`、`Size`、`Product Code` 与 `Publisher` 字段，按清单中的原始值展示。

示例：

<ChatExample
  :log="[
    '用户：~3dsdb 000400000008C400',
    '机器人：Name: Tomodachi Life™',
    'UID: 50010000021615',
    'TitleID: 000400000008C400',
  ]"
/>
