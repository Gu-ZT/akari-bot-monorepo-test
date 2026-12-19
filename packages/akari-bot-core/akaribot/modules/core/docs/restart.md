---
order: 56
---

# restart

此模块用于重启全部子进程。模块级权限为超级用户。

## 命令

### `restart`

<CommandUsage usage="restart [--force]" permission="superuser" excluded="Web" :options="[{flag: '--force', desc: '跳过确认与等待强制重启'}]" />

此命令用于重启机器人的全部子进程：

- 默认先请求确认，确认后再等待正在执行的命令结束。若确认消息发送失败，机器人会取消重启并提示改用 `--force`。若 60 秒内仍有命令未结束，机器人会提示超时并强制重启。
- 若已有重启流程正在等待或执行，再次发送 <CommandInline command="restart" /> 会提示机器人已在重启中。
- 指定 `--force` 时会跳过确认与等待。若此时已有重启处于等待状态，该选项会将其立即转为强制重启。
- 执行前将发起会话写入 `data/private/<client>/.cache_restart_author`。
- Server 进程返回退出码 33，随后由守护进程重启全部子进程。重启完成后，机器人会在原场景发送提示信息。
- 此命令仅在子进程模式下可用，在 Web 平台中不可用。

<ChatExample
  :messages="[
    { role: 'user', text: '~restart' },
    { role: 'bot', key: 'core.message.restart.wait', params: { count: 1 } },
    { role: 'user', text: '~restart' },
    { role: 'bot', key: 'core.message.restart.in_progress' },
    { role: 'user', text: '~restart --force' },
    { role: 'bot', key: 'core.message.restart.restarting' },
  ]"
/>
