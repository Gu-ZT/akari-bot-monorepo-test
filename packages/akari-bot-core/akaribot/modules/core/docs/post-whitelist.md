---
order: 54
---

# post-whitelist

此模块用于设置目标群聊的主动推送优先级。模块级权限为超级用户。

## 命令

### `post-whitelist`

<CommandUsage usage="post-whitelist <group_id> (true|false)" :params="['group_id=QQ 群 ID，必须带平台前缀', 'true|false=启用或停用主动推送白名单']" permission="superuser" platforms="QQ" :aliases="['post_whitelist']" />

此命令用于设置指定群聊的主动推送白名单状态。`<group_id>` 必须是以 `QQ|Group|` 开头的完整 ID。若数据库中尚无该群聊的场景记录，机器人会先请求确认，确认通过后再创建记录。

此开关的值写入场景数据的 `in_post_whitelist`。适配器在主动推送时根据此设置将场景排入高优先级队列。

<ChatExample
  scope="qq.group"
  :messages="[
    { role: 'user', text: '~post-whitelist QQ|Group|736194825 true' },
    { role: 'bot', key: 'core.message.set.option.edit.success', params: { k: 'in_post_whitelist', v: 'True' } },
  ]"
/>
