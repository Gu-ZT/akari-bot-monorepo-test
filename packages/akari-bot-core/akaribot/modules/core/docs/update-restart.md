---
order: 59
---

# update&restart

此模块用于更新机器人并重启进程。模块内的命令均需要超级用户权限。

## 命令

### `update&restart`

<CommandUsage usage="update&restart [--force]" permission="superuser" excluded="Web" :options="[{flag: '--force', desc: '跳过确认，强制重置与更新源代码并强制重启'}]" :aliases="['u&r']" />

此命令仅在子进程模式下可用，在 Web 平台中不可用。触发后先更新，随后进入重启流程。

指定 `--force` 选项时跳过确认与等待。未指定该选项时，你需要先完成确认，机器人随后等待其他正在执行的命令结束。

更新成功并发送报告后，进程按 `restart` 流程退出，由守护进程重启全部子进程。未指定 `--force` 且更新未成功时，机器人会取消重启并输出提示信息。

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
