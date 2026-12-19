---
order: 54
---

# post-whitelist

设置目标 QQ 群聊的主动推送白名单状态，需要超级用户权限。

## 命令

### `post-whitelist`

<CommandUsage usage="post-whitelist <group_id> (true|false)" :params="['group_id=QQ 群 ID，必须带平台前缀', 'true|false=启用或停用主动推送白名单']" permission="superuser" platforms="QQ" :aliases="['post_whitelist']" />

`<group_id>` 必须是以 `QQ|Group|` 开头的完整 ID。数据库中尚无该群聊的场景记录时，会先请求确认再创建。

此开关的值写入场景数据的 `in_post_whitelist`。适配器在主动推送时根据此设置将场景排入高优先级队列。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~post-whitelist QQ|Group|736194825 true' },
    { role: 'bot', key: 'core.message.set.option.edit.success', params: { k: 'in_post_whitelist', v: 'True' } },
  ]"
/>
