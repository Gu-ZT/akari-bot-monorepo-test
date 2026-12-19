---
order: 53
---

# post

向指定场景或全部已启用场景推送主动消息，全模块需要超级用户权限。发送前均会请求确认。

## 主动推送

### `post`

<CommandUsage usage="post <target> <post_msg>" :params="['target=目标场景 ID，必须带平台前缀', 'post_msg=推送内容，支持 KE 码']" permission="superuser" />

向指定场景推送消息。`<target>` 必须带平台前缀，缺少前缀时会提示当前场景使用的前缀。

`<post_msg>` 支持 KE 码（富媒体消息占位符，参见[占位符](../../../core/docs/placeholders.md)）。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~post QQ|Group|891405623 今晚 23:00 例行维护。' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.post.confirm', params: { target: 'QQ|Group|891405623' } },
        '今晚 23:00 例行维护。',
      ],
    },
    { role: 'user', text: '是' },
    { role: 'bot', key: 'core.message.post.success' },
  ]"
/>

### `post global`

<CommandUsage usage="post global <post_msg>" :params="['post_msg=广播内容，支持 KE 码']" permission="superuser" />

向全部已启用的场景广播消息。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~post global 全部群聊将于今晚 23:00 重启。' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.post.global.confirm' },
        '全部群聊将于今晚 23:00 重启。',
      ],
    },
    { role: 'user', text: '是' },
    { role: 'bot', key: 'core.message.post.success' },
  ]"
/>
