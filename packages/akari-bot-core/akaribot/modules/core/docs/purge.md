---
order: 17
---

# purge

清理实例缓存目录，需要超级用户权限。

## 命令

### `purge`

<CommandUsage usage="purge" permission="superuser" />

清空实例的 `cache/` 目录，目录为空时返回提示。

此模块同时注册了定时清理任务，按 `auto_purge_crontab` 执行（默认值定义于 `config/global/config.global.toml`，为 `0 0 * * *`），清理范围与 <CommandInline command="purge" /> 命令相同。

<ChatExample
  :messages="[
    { role: 'user', text: '~purge' },
    { role: 'bot', key: 'core.message.purge.success' },
  ]"
/>
