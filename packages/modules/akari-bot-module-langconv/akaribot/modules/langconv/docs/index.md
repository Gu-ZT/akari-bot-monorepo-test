# langconv

在简体中文、繁体中文（香港）与繁体中文（台湾）之间转换文本。

## 命令

### `langconv`

<CommandUsage usage="langconv <language> <content>" :params="['language=目标语言，如 zh-tw', 'content=待转换文本']" permission="public" :aliases="['lc']" />

按指定目标语言转换文本，结果直接作为消息正文返回。

- 可选目标值为 `zh-cn`（简体）、`zh-hk`（繁体香港）与 `zh-tw`（繁体台湾）。仅输入 `cn`、`hk`、`tw` 时会自动补上 `zh-` 前缀。
- 地区后缀不区分大小写，分隔符支持 `-` 或 `_`，但完整写法中的 `zh` 前缀必须小写。
- 传入不支持的语言代码或大写前缀（例如 `ZH-TW`）时，返回不支持提示。

示例：

<ChatExample
  :log="[
    '用户：~langconv zh-tw 这个软件很好用',
    '机器人：這個軟體很好用',
  ]"
/>
