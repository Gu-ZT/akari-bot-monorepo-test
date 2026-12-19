# tweet

通过推文 ID 或聊天中的推文链接拉取推文内容，渲染为摘要图片并附带原推文链接。

## 命令

### `tweet`

<CommandUsage usage="tweet <tweet>" :params="['tweet=推文 ID，纯数字']" permission="public" :aliases="['x']" />

传入纯数字推文 ID，成功后先发送摘要图片，再附带原推文链接。推文不存在或访问受限时提示未找到推文。正文、作者名称或用户名命中不合规内容时返回彩蛋回复。

聊天消息内出现以下 2 类链接（兼容 `http://`、`https://` 与 `www.` 前缀）时会自动触发，返回结果与命令一致，且不显示“正在输入”状态：

- `twitter.com/<用户>/status/<推文 ID>`
- `x.com/<用户>/status/<推文 ID>`

示例：

<ChatExample
  :log="[
    '用户：~tweet 20',
    '机器人：![推文截图](tweet-example.png)',
    'https://x.com/jack/status/20',
  ]"
/>
