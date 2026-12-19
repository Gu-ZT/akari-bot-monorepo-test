---
order: 52
---

# echo

按纯文本原文复述消息内容，全模块需要超级用户权限。

## 命令

### `echo`

<CommandUsage :usage="['echo', 'echo [<display_msg>]']" :params="['display_msg=要原文复述的消息内容']" permission="superuser" />

跳过消息元素解析，直接输出传入文本。省略参数时等待你发送下一条消息，再复述其显示文本。

<ChatExample
  :messages="[
    { role: 'user', text: '~echo' },
    { role: 'bot', key: 'core.message.echo.prompt' },
    { role: 'user', text: '今晚 20:00 开始联机，记得更新整合包。' },
    { role: 'bot', text: '今晚 20:00 开始联机，记得更新整合包。' },
  ]"
/>
