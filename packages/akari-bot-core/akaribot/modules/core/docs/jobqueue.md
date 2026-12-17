---
order: 55
---

# jobqueue

此模块可以清空数据库后端的 JobQueue 任务队列。模块级权限为超级用户。

## 命令

### `jobqueue clear`

<CommandUsage usage="jobqueue clear" permission="superuser" />

此命令用于清空数据库后端的 JobQueue 任务队列，正在执行的任务也会一并删除。

<ChatExample
  :messages="[
    { role: 'user', text: '~jobqueue clear' },
    { role: 'bot', key: 'message.success' },
  ]"
/>
