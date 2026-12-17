---
order: 13
---

# auth

此模块用于将指定模块的超级用户权限授予其他用户。模块级权限为超级用户。授权仅对声明了 `required_superuser` 的模块生效。

## 权限转授

### `auth add`

<CommandUsage usage="auth add <user> <module>" :params="['user=带平台前缀的用户完整 ID', 'module=声明了仅超级用户授权使用的模块名']" permission="superuser" />

此命令将指定模块的超级用户权限授予目标用户。执行前需要按提示确认，授权信息中会同时记录授权者。目标模块未声明 `required_superuser` 时，此命令会被拒绝。

<ChatExample
  :messages="[
    { role: 'user', text: '~auth add QQ|284719305 update' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.confirm' },
        {
          key: 'message.wait.confirm.prompt.strict',
          params: {
            token: { key: 'core.message.auth.add.confirm.token', params: { user: 'QQ|284719305', module: 'update' } },
          },
        },
      ],
    },
    { role: 'user', text: '我授权用户 QQ|284719305 使用模块 update。' },
    { role: 'bot', key: 'core.message.auth.add.success', params: { user: 'QQ|284719305', module: 'update' } },
  ]"
/>

### `auth remove`

<CommandUsage usage="auth remove <user> <module>" :params="['user=带平台前缀的用户完整 ID', 'module=声明了仅超级用户授权使用的模块名']" permission="superuser" />

此命令用于撤销授权，仅删除当前用户自身授予的条目。授权者失去超级用户身份后，对应的授权随之失效。

<ChatExample
  :messages="[
    { role: 'user', text: '~auth remove QQ|284719305 update' },
    { role: 'bot', key: 'core.message.auth.remove.success', params: { user: 'QQ|284719305', module: 'update' } },
  ]"
/>

### `auth list`

<CommandUsage usage="auth list <user>" :params="['user=带平台前缀的用户完整 ID']" permission="superuser" />

此命令用于列出用户获得的模块授权。

<ChatExample
  :messages="[
    { role: 'user', text: '~auth list QQ|284719305' },
    {
      role: 'bot',
      key: 'core.message.auth.list.entry',
      params: { user: 'QQ|284719305', authorized_by: 'QQ|519402863', module: 'update' },
    },
  ]"
/>
