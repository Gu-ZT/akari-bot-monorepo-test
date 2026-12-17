---
order: 14
---

# superuser

此模块用于维护超级用户名单。模块内全部命令均需要超级用户权限。

## 超级用户管理

### `superuser add`

<CommandUsage usage="superuser add <user>" :params="['user=带平台前缀的用户完整 ID']" permission="superuser" :aliases="['su add']" />

此命令将用户设置为超级用户。若数据库中尚无该用户的 Union 记录，机器人会先请求确认，确认通过后再创建记录。

<ChatExample
  :messages="[
    { role: 'user', text: '~superuser add QQ|284719305' },
    { role: 'bot', key: 'core.message.superuser.add.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

### `superuser remove`

<CommandUsage usage="superuser remove <user>" :params="['user=带平台前缀的用户完整 ID']" permission="superuser" :aliases="['su remove']" />

此命令撤销指定用户的超级用户身份。撤销你本人的超级用户身份时，机器人会要求输入确认内容。

`config.toml` 中的 `base_superuser` 是基础超级用户名单，启动时写入数据库，仅可通过配置文件维护。

<ChatExample
  :messages="[
    { role: 'user', text: '~superuser remove QQ|284719305' },
    { role: 'bot', key: 'core.message.superuser.remove.success', params: { sender: 'QQ|284719305' } },
  ]"
/>
