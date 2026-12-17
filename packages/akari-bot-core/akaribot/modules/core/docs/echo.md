---
order: 52
---

# echo

此模块可以原文复述消息内容。模块级权限为超级用户。

## 命令

### `echo`

<CommandUsage :usage="['echo', 'echo [<display_msg>]']" :params="['display_msg=要原文复述的消息内容']" permission="superuser" />

此命令会按纯文本原文复述输入的内容，跳过消息元素解析。省略参数时，此命令会等待你发送下一条消息，再复述该消息的显示文本。

<ChatExample
  :messages="[
    { role: 'user', text: '~echo' },
    { role: 'bot', key: 'core.message.echo.prompt' },
    { role: 'user', text: '今晚 20:00 开始联机，记得更新整合包。' },
    { role: 'bot', text: '今晚 20:00 开始联机，记得更新整合包。' },
  ]"
/>
