---
order: 58
---

# update

此模块用于更新机器人及其依赖项。模块内命令均需要超级用户权限。

## 命令

### `update`

<CommandUsage usage="update [--force]" permission="superuser" :options="[{flag: '--force', desc: '强制重置与更新源代码'}]" />

- 更新通过 `akaribot module update --all --non-interactive --defer-runtime --json` 执行。
- 机器人与 Server 进程仅以只读方式读取配置，配置写入与数据库迁移均由 CLI 子进程执行。
- 在使用 Nuitka 打包的运行环境下，此命令会拒绝执行，并提示手动下载新版本完成替换。
- 执行报告列出成功、失败与跳过的包。
- 若存在尚未热加载的包，机器人会提示执行 <CommandInline command="restart" />。若全部包均已完成热加载，执行报告会直接说明该状态。

<ChatExample
  :messages="[
    { role: 'user', text: '~update' },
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
        {
          key: 'core.message.update.report.reload_pending',
          params: { items: 'akari-bot-core' },
        },
      ],
    },
  ]"
/>
