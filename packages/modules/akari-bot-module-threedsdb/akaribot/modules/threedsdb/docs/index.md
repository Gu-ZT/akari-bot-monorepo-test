# 3dsdb

此模块可以在 3DS 应用清单中按名称或 Title ID 检索，返回应用名称、应用唯一标识（UID）、Title ID、版本、体积、产品编号与发行商信息。

## 命令

### `3dsdb`

<CommandUsage usage="3dsdb <keywords>" :params="['keywords=应用名称或 Title ID']" permission="public" />

此命令在 3DS 应用清单中按关键词检索。检索规则：

- 关键词全部为数字时，按 `TitleID` 匹配子串。
- 关键词包含非数字字符时，按应用名称匹配子串（不区分大小写）。
- 清单覆盖日版、台版、韩版、美版与欧版，匹配到的条目按字段逐行展示。
- 最多输出 10 条。达到上限时追加“结果过多，请提供更具体的关键词”提示。
- 未匹配到任何结果时返回未找到应用的提示。

每个条目包含 `Name`、`UID`、`TitleID`、`Version`、`Size`、`Product Code` 与 `Publisher` 字段，按清单中的原始值展示。

<ChatExample
  :log="[
    '用户：~3dsdb 000400000008C400',
    '机器人：Name: Tomodachi Life™',
    'UID: 50010000021615',
    'TitleID: 000400000008C400',
  ]"
/>
