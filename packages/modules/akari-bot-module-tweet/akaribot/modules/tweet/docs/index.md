# tweet

此模块可以根据推文 ID 或消息中的推文链接获取推文内容，渲染为摘要图片并附带原推文链接。

## 命令

### `tweet`

<CommandUsage usage="tweet <tweet>" :params="['tweet=推文 ID，纯数字']" permission="public" :aliases="['x']" />

此命令用于根据推文 ID 获取摘要图片，并附带原推文链接。

说明：

- 推文 ID 必须为纯数字。
- 获取成功后，机器人会先发送摘要图片，再附带原推文链接。
- 推文不存在或访问受限时，机器人会返回未找到推文的提示。
- 推文正文、作者名称或用户名包含不合规内容时，机器人会返回彩蛋回复。

聊天消息中包含推文链接时，机器人也会自动识别并解析。自动识别触发时，机器人不会显示“正在输入”状态。

自动识别支持以下 2 类链接，均兼容 `http://`、`https://` 与 `www.` 前缀：

- `twitter.com/<用户>/status/<推文 ID>`
- `x.com/<用户>/status/<推文 ID>`

自动识别的返回内容与 <CommandInline command="tweet" /> 命令一致。

示例：

<ChatExample
  :log="[
    '用户：~tweet 20',
    '机器人：![推文截图](tweet-example.png)',
    'https://x.com/jack/status/20',
  ]"
/>
