---
order: 51
---

# say

将输入内容按消息链格式解析后发送（跳过引用原消息），全模块需要超级用户权限。

## 消息渲染

### `say`

<CommandUsage usage="say <display_msg>" :params="['display_msg=要复述的消息内容']" permission="superuser" />

按消息链解析并发送内容。包含发送者平台前缀的用户 ID 会转换为 AT 码（行内用户提及占位符，参见[占位符](../../../core/docs/placeholders.md)），发送后渲染为提及该用户。

<ChatExample
  :messages="[
    { role: 'user', text: '~say 今晚 23:00 例行维护，请提前保存。' },
    { role: 'bot', text: '今晚 23:00 例行维护，请提前保存。' },
  ]"
/>

### `say md`

<CommandUsage usage="say md <display_msg>" :params="['display_msg=要复述的消息内容']" permission="superuser" />

按 Markdown 格式发送内容，并附加按钮示例。

<ChatExample
  :messages="[
    { role: 'user', text: '~say md **维护通知**：今晚 23:00 重启。' },
    { role: 'bot', markdown: true, text: '**维护通知**：今晚 23:00 重启。' },
  ]"
/>
