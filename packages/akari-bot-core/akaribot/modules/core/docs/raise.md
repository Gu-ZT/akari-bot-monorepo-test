---
order: 57
---

# raise

抛出 `TestException` 以验证错误上报流程，需要超级用户权限。

## 命令

### `raise`

<CommandUsage usage="raise [<args>]" :params="['args=异常信息，省略时用内置文案']" permission="superuser" />

将传入参数作为异常信息抛出，省略时使用内置文案。

<ChatExample
  :messages="[
    { role: 'user', text: '~raise 测试错误上报' },
    {
      role: 'bot',
      lines: [
        { key: 'error.message.prompt' },
        '测试错误上报',
        { key: 'error.message.prompt.report' },
      ],
    },
  ]"
/>
