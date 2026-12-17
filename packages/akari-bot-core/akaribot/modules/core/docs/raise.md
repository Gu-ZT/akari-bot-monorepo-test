---
order: 57
---

# raise

此模块用于抛出 `TestException`，验证错误上报流程。模块级权限为超级用户。

## 命令

### `raise`

<CommandUsage usage="raise [<args>]" :params="['args=异常信息，省略时用内置文案']" permission="superuser" />

此命令将传入的参数作为异常信息抛出，省略参数时使用内置文案。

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
