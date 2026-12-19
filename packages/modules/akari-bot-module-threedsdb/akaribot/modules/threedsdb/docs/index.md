# 3dsdb

在内置的 Nintendo 3DS 应用清单中按名称或 Title ID 搜索应用，返回 `Name`、`UID`、`TitleID`、`Version`、`Size`、`Product Code` 与 `Publisher` 原始字段。

## 命令

### `3dsdb`

<CommandUsage usage="3dsdb <keywords>" :params="['keywords=应用名称或 Title ID']" permission="public" />

清单覆盖日版、台版、韩版、美版与欧版，匹配方式随输入自动切换：

- 纯数字关键词：匹配 `TitleID` 子串。
- 含非数字字符：不区分大小写匹配应用名称子串。

单次最多返回 10 条结果，达到上限时在末尾提示缩小关键词范围。无匹配项时提示未找到结果。

示例：

<ChatExample
  :log="[
    '用户：~3dsdb 000400000008C400',
    '机器人：Name: Tomodachi Life™',
    'UID: 50010000021615',
    'TitleID: 000400000008C400',
  ]"
/>
