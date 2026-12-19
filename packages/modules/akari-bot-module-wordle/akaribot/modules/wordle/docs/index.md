# wordle

在聊天里玩 5 字母英文单词 Wordle 猜词游戏。每局最多尝试 6 次，每次提交后按字母与位置给出绿、黄、灰 3 色反馈。

## 命令

### `wordle`

<CommandUsage usage="wordle [--hard] [--trial]" permission="public" :options="[{flag: '--hard', desc: '使用困难模式。'}, {flag: '--trial', desc: '使用挑战模式。'}]" />

开启一局新游戏，`--hard`（困难模式）与 `--trial`（挑战模式）可叠加使用。开局后直接在会话发送 5 字母英文单词即可猜词（不区分大小写）。会话已有进行中的对局，或非超级用户处于冷却期时，会返回相应提示。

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

提前结束当前会话的对局，公布答案并附带剑桥词典链接。无进行中的对局时返回停止失败的提示。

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

- 答案随机取自内置答案词表，提交的猜测必须存在于可提交词表中。
- 绿色表示字母与位置均正确，黄色表示字母正确但位置错误，灰色表示目标词不含该字母或该字母匹配次数已耗尽。
- 困难模式要求后续猜测保留已知的绿色字母位置，并包含足够数量的黄色字母。
- 普通模式下会话内任意成员均可猜词，挑战模式下仅接受发起者本人的猜测。
- 6 次尝试均未猜中时，机器人公布答案并附带剑桥词典链接。
- 挑战模式猜中可获得花瓣奖励：前 3 次猜中得 2 枚，第 4 至 6 次猜中得 1 枚，叠加困难模式再加 1 枚。
- 非超级用户连续 2 次开局需间隔至少 180 秒，对局结束或执行 <CommandInline command="wordle stop" /> 后重置冷却时间。

对局状态按会话隔离，1 小时后过期，重启服务后对局中断。
