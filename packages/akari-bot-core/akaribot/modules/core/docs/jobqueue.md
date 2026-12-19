---
order: 55
---

# jobqueue

清空数据库后端的 JobQueue 任务队列，需要超级用户权限。

## 命令

### `jobqueue clear`

<CommandUsage usage="jobqueue clear" permission="superuser" />

删除队列中的全部任务，正在执行的任务也会一并清除。

<ChatExample
  :messages="[
    { role: 'user', text: '~jobqueue clear' },
    { role: 'bot', key: 'message.success' },
  ]"
/>
