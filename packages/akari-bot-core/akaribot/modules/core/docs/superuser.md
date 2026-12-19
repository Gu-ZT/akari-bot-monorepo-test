---
order: 14
---

# superuser

维护超级用户名单，全部命令均需要超级用户权限。

## 超级用户管理

### `superuser add`

<CommandUsage usage="superuser add <user>" :params="['user=带平台前缀的用户完整 ID']" permission="superuser" :aliases="['su add']" />

将指定用户设为超级用户。数据库中尚无该用户的 Union 记录时，会先请求确认再创建。

<ChatExample
  :messages="[
    { role: 'user', text: '~superuser add QQ|284719305' },
    { role: 'bot', key: 'core.message.superuser.add.success', params: { sender: 'QQ|284719305' } },
  ]"
/>

### `superuser remove`

<CommandUsage usage="superuser remove <user>" :params="['user=带平台前缀的用户完整 ID']" permission="superuser" :aliases="['su remove']" />

撤销指定用户的超级用户身份。撤销自身身份时需要输入确认内容。

`config.toml` 中的 `base_superuser` 是基础超级用户名单，启动时写入数据库，仅可通过配置文件维护。

<ChatExample
  :messages="[
    { role: 'user', text: '~superuser remove QQ|284719305' },
    { role: 'bot', key: 'core.message.superuser.remove.success', params: { sender: 'QQ|284719305' } },
  ]"
/>
