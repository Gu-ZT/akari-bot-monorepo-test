# langconv

此模块用于在简体中文、繁体中文（香港）与繁体中文（台湾）之间转换文本。

## 命令

### `langconv`

<CommandUsage usage="langconv <language> <content>" :params="['language=目标语言，如 zh-tw', 'content=待转换文本']" permission="public" :aliases="['lc']" />

此命令用于将文本转换为指定的目标语言。`<language>` 支持 `zh-cn`、`zh-hk` 与 `zh-tw`。省略 `zh-` 前缀传入 `cn`、`hk` 或 `tw` 时，模块会自动补全为对应的完整代码。

前缀检查区分大小写，传入大写前缀（例如 `ZH-TW`）时，机器人会返回语言不受支持的提示。后缀的大小写以及使用连字符或下划线均不影响解析。

若目标语言超出支持范围，机器人将返回语言不受支持的提示。`<content>` 为待转换的文本，转换结果直接作为消息正文返回。

<ChatExample
  :log="[
    '用户：~langconv zh-tw 这个软件很好用',
    '机器人：這個軟體很好用',
  ]"
/>
