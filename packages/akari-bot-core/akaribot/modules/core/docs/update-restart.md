---
order: 59
---

# update&restart

依次执行更新与进程重启，需要超级用户权限。

## 命令

### `update&restart`

<CommandUsage usage="update&restart [--force]" permission="superuser" excluded="Web" :options="[{flag: '--force', desc: '跳过确认，强制重置与更新源代码并强制重启'}]" :aliases="['u&r']" />

仅在子进程模式下可用（不支持 Web 平台）。触发后先执行更新，成功后发送报告并按 `restart` 流程退出，由守护进程重启全部子进程。

- 未指定 `--force` 时，需要先完成确认，并等待其他正在执行的命令结束。若更新未成功，会取消重启并提示。
- 指定 `--force` 时，跳过确认与等待并强制执行更新与重启。

<ChatExample
  :messages="[
    { role: 'user', text: '~update&restart --force' },
    {
      role: 'bot',
      lines: [
        {
          key: 'core.message.update.report.success',
          params: {
            updated: 3,
            source: {
              key: 'core.message.update.report.source',
              params: { path: '/usr/local/bin/akaribot', returncode: 0 },
            },
          },
        },
        {
          key: 'core.message.update.report.line_updated',
          params: {
            items: {
              parts: [
                'akari-bot-core',
                { key: 'message.delimiter' },
                'akari-bot-module-dice',
                { key: 'message.delimiter' },
                'akari-bot-module-petal',
              ],
            },
          },
        },
      ],
    },
    { role: 'bot', key: 'core.message.restart.restarting' },
  ]"
/>
