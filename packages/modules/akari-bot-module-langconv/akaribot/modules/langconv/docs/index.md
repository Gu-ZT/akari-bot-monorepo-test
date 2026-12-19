# langconv

此模块用于在简体中文、繁体中文（香港）与繁体中文（台湾）之间转换文本。

## 命令

### `langconv`

<CommandUsage usage="langconv <language> <content>" :params="['language=目标语言，如 zh-tw', 'content=待转换文本']" permission="public" :aliases="['lc']" />

此命令用于将文本转换为指定的目标语言。

说明：

- `<language>` 用于指定目标语言，可选值为 `zh-cn`、`zh-hk` 与 `zh-tw`，分别对应简体中文、繁体中文（香港）与繁体中文（台湾）。仅传入 `cn`、`hk` 或 `tw` 时，模块会自动补全 `zh-` 前缀。
- 地区后缀（`cn`、`hk`、`tw`）不区分大小写。使用完整写法时，`zh` 前缀必须为小写，前缀与后缀之间可以使用连字符（`-`）或下划线（`_`）分隔。
- `<content>` 为待转换的文本，转换结果会直接作为消息正文返回。
- 若 `<language>` 超出支持范围，或 `zh` 前缀包含大写字母（例如 `ZH-TW`），机器人会返回不支持该语言的提示。

示例：

<ChatExample
  :log="[
    '用户：~langconv zh-tw 这个软件很好用',
    '机器人：這個軟體很好用',
  ]"
/>
