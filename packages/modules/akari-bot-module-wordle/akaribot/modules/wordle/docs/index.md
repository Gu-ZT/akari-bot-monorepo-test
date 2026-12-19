# wordle

此模块用于运行 Wordle 猜词游戏。你需要猜测一个包含 5 个字母的英文单词，最多可以尝试 6 次。每次提交猜测后，机器人会按字母与位置提供绿、黄、灰 3 种颜色反馈。

## 命令

### `wordle`

<CommandUsage usage="wordle [--hard] [--trial]" permission="public" :options="[{flag: '--hard', desc: '使用困难模式。'}, {flag: '--trial', desc: '使用挑战模式。'}]" />

此命令用于开始新游戏，每局最多可以尝试 6 次。指定 `--hard` 与 `--trial` 可分别启用困难模式与挑战模式，2 个选项可以同时使用。

开局后，在会话中直接发送 5 个字母的英文单词即可提交猜测，输入不区分大小写。若当前会话存在运行中的对局，或非超级用户处于冷却时间内，此命令会返回对局运行中或冷却中的提示。

示例：

<ChatExample
  caption="答案 cigar，3 次猜中。图片为实际渲染结果。"
  :image-width="320"
  :messages="[
    { role: 'user', text: '~wordle' },
    {
      role: 'bot',
      lines: [
        '![棋盘](wordle-start-board.png)',
        '![键盘](wordle-start-keyboard.png)',
        { key: 'wordle.message.start' },
      ],
    },
    { role: 'user', text: 'crane' },
    {
      role: 'bot',
      lines: [
        '![棋盘](wordle-guess1-board.png)',
        '![键盘](wordle-guess1-keyboard.png)',
      ],
    },
    { role: 'user', text: 'shine' },
    {
      role: 'bot',
      lines: [
        '![棋盘](wordle-guess2-board.png)',
        '![键盘](wordle-guess2-keyboard.png)',
      ],
    },
    { role: 'user', text: 'cigar' },
    {
      role: 'bot',
      lines: [
        '![棋盘](wordle-guess3-board.png)',
        '![键盘](wordle-guess3-keyboard.png)',
        { key: 'wordle.message.finish.success', params: { attempt: 3 } },
      ],
    },
  ]"
/>

### `wordle stop`

<CommandUsage usage="wordle stop" permission="public" />

此命令用于结束当前对局，公布答案并附带剑桥词典链接。若当前会话不存在运行中的对局，此命令会返回停止失败的提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wordle stop' },
    {
      role: 'bot',
      parts: [
        { key: 'wordle.message.stop', params: { answer: 'cigar' } },
        '`https://dictionary.cambridge.org/dictionary/english/cigar`',
      ],
    },
  ]"
/>

## 游戏规则

- 答案从内置词表中随机抽取，提交的单词必须包含在可提交词表中。
- 绿色表示字母与位置均正确，黄色表示字母正确但位置错误。灰色表示目标单词不包含该字母，或该字母的匹配次数已用尽。
- 困难模式下，后续提交的单词必须保留上一回合的绿色字母位置，并确保黄色字母的出现次数达到要求。
- 普通模式下，会话内任意成员均可以提交猜测。挑战模式下，每回合仅接受对局发起者本人提交的猜测。
- 若 6 次尝试均未猜中，机器人会公布答案并附带剑桥词典链接。
- 挑战模式下猜中可获得花瓣奖励。前 3 次猜中奖励 2 枚花瓣，第 4 至 6 次猜中奖励 1 枚。若同时启用困难模式，额外奖励 1 枚。
- 非超级用户 2 次开局的时间间隔不得少于 180 秒。对局结束或执行 <CommandInline command="wordle stop" /> 后，冷却时间会重置。
- 对局状态按会话相互隔离，并在 1 小时后过期。机器人服务重启后，对局会中断。
