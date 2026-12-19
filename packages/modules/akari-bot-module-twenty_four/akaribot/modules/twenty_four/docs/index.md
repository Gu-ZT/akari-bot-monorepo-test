# twenty-four

在聊天里玩二十四点算术游戏，也支持传入 4 个数字直接求解。开局时机器人随机给出 4 个 1 到 13 的整数，用加、减、乘、除与括号凑出 24（或判定无解）。

## 命令

### `twenty-four`

<CommandUsage usage="twenty-four" permission="public" :aliases="['twenty_four', 'twentyfour', '24']" />

开始一局新游戏，等待你提交算式或回答“无解”。当前会话已有进行中的对局时，提示先结束当前对局。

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

提前终止当前会话的对局。无进行中的对局时返回停止失败的提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~twenty-four stop' },
    { role: 'bot', key: 'game.message.stop' },
  ]"
/>

### `twenty-four solve`

<CommandUsage usage="twenty-four solve <num1> <num2> <num3> <num4>" :params="['num1=第一个数，取值 1 到 13', 'num2=第二个数，取值 1 到 13', 'num3=第三个数，取值 1 到 13', 'num4=第四个数，取值 1 到 13']" permission="public" :aliases="['twenty_four solve', 'twentyfour solve', '24 solve']" />

列出指定 4 个整数（均在 1 到 13 范围内）的全部解法，无解时返回无解提示。

- 当前会话有运行中的对局时，拒绝执行并提示先结束对局。
- 实例启用花瓣系统时，非超级用户每次求解扣除 4 花瓣，余额不足时终止执行。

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

- 4 个数字必须且仅能各用 1 次，运算符仅限四则运算与括号。
- 表达式语法错误或使用的数字不符时返回错误提示。
- 判定无解时可回复“无解”“無解”“none”“n/a”“na”或“n.a.”（英文不区分大小写）。
- 启用花瓣系统时，答对或在确实无解时回答无解奖励 1 花瓣。有解却误答无解扣除 1 花瓣并给出其中一组解。

对局状态按会话隔离，1 小时后自动过期，重启服务后对局中断。
