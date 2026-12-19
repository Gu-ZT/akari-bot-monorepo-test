# twenty-four

此模块用于运行二十四点算术游戏，并支持算式求解。对局中机器人会随机生成 4 个取值范围为 1 到 13 的整数，你需要通过加、减、乘、除与括号使计算结果为 24。

你也可以指定 4 个整数，由机器人列出全部解，或在无解时返回提示。

## 命令

### `twenty-four`

<CommandUsage usage="twenty-four" permission="public" :aliases="['twenty_four', 'twentyfour', '24']" />

此命令用于开始新游戏，机器人会随机生成 4 个取值范围为 1 到 13 的整数，并等待你提交算式或回答“无解”。

当前会话存在运行中的对局时，机器人会提示已有对局尚未结束。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~twenty-four' },
    { role: 'bot', key: 'twenty_four.message', params: { numbers: '(3, 8, 3, 1)' } },
    { role: 'user', text: '3*(8+1)-3' },
    { role: 'bot', key: 'twenty_four.message.correct' },
  ]"
/>

### `twenty-four stop`

<CommandUsage usage="twenty-four stop" permission="public" :aliases="['twenty_four stop', 'twentyfour stop', '24 stop']" />

此命令用于结束当前对局。当前会话无运行中的对局时，机器人会返回停止失败的提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~twenty-four stop' },
    { role: 'bot', key: 'game.message.stop' },
  ]"
/>

### `twenty-four solve`

<CommandUsage usage="twenty-four solve <num1> <num2> <num3> <num4>" :params="['num1=第一个数，取值 1 到 13', 'num2=第二个数，取值 1 到 13', 'num3=第三个数，取值 1 到 13', 'num4=第四个数，取值 1 到 13']" permission="public" :aliases="['twenty_four solve', 'twentyfour solve', '24 solve']" />

此命令用于列出指定 4 个整数的全部解。

说明：

- 4 个整数的取值范围均必须为 1 到 13，超出范围时机器人会提示检查输入。
- 存在有效解时，机器人会逐条列出全部解。组合无解时，机器人会返回无解提示。
- 实例启用花瓣系统时，非超级用户执行此命令会扣除 4 花瓣，余额不足时终止执行。
- 当前会话存在运行中的对局时，机器人会拒绝执行并提示先结束当前对局。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~twenty-four solve 1 5 5 5' },
    {
      role: 'bot',
      lines: [
        { key: 'twenty_four.message.solve.prompt', params: { numbers: '(1, 5, 5, 5)' } },
        '5*(5-1/5)',
      ],
    },
  ]"
/>

## 游戏规则

- 4 个数字均必须且仅可以使用 1 次，仅允许四则运算与括号。
- 你提交算术表达式后，机器人按计算结果是否为 24 判定正误。表达式语法无效或使用的数字不符时，机器人会返回错误提示。
- 组合无解时可以回答“无解”“無解”“none”“n/a”“na”“n.a.”之一（英文不区分大小写）。
- 提交正确算式或在组合确实无解时回答无解，机器人会奖励 1 花瓣。组合存在解却回答无解时，机器人会扣除 1 花瓣，并提供其中一组解。
- 花瓣的增减仅在实例启用花瓣系统时生效。

对局状态按会话相互隔离，1 小时后自动过期。机器人服务重启后，当前对局会中断。
