# wordle

此模块用于运行英文五字母猜词（Wordle）游戏。你需要猜测一个包含 5 个字母的英文单词，最多可以尝试 6 次。每次提交后，机器人会按照字母与对应位置提供绿、黄、灰三色状态反馈。

## 命令

### `wordle`

<CommandUsage usage="wordle [--hard] [--trial]" permission="public" :options="[{flag: '--hard', desc: '使用困难模式。'}, {flag: '--trial', desc: '使用挑战模式。'}]" />

此命令用于开始新游戏，一局最多可以尝试 6 次。指定 `--hard` 与 `--trial` 可分别启用困难模式与挑战模式，两个选项可以同时使用。

<ChatExample
  caption="答案 cigar，三次猜中。图片为实际渲染结果。"
  :image-width="320"
  :log="[
    '用户：~wordle',
    '机器人：![棋盘](wordle-start-board.png)',
    '![键盘](wordle-start-keyboard.png)',
    '游戏开始，你需要猜一个由 5 个字母组成的单词，你有 6 次机会。',
    '绿色表示字母和位置都正确，黄色表示字母正确但位置不正确，灰色表示单词中不包含该字母。',
    '用户：crane',
    '机器人：![棋盘](wordle-guess1-board.png)',
    '![键盘](wordle-guess1-keyboard.png)',
    '用户：shine',
    '机器人：![棋盘](wordle-guess2-board.png)',
    '![键盘](wordle-guess2-keyboard.png)',
    '用户：cigar',
    '机器人：![棋盘](wordle-guess3-board.png)',
    '![键盘](wordle-guess3-keyboard.png)',
    '祝贺！你在 3 回合内完成了游戏。',
  ]"
/>

### `wordle stop`

<CommandUsage usage="wordle stop" permission="public" />

此命令用于结束当前对局，公布答案并附带剑桥词典链接。若当前会话不存在运行中的对局，此命令会返回停止失败的提示。

<ChatExample
  :log="[
    '用户：~wordle stop',
    '机器人：已停止，答案为：cigar。',
    '查询词典：',
  ]"
/>

## 游戏规则

- 答案从内置词表中随机抽取，所猜词汇必须包含在可提交词表中。
- 绿色表示字母与位置均正确，黄色表示字母正确但位置错误。灰色表示目标单词不包含该字母，或该字母的匹配次数已用尽。
- 困难模式要求后续提交保留上一回合的绿色字母位置，并保证黄色字母的出现次数达到要求。
- 普通模式下，会话内任意成员均可以提交猜测。挑战模式下，每回合仅接受对局发起者本人提交的猜测。
- 若超过 6 次仍未猜中，机器人将公布答案并附带剑桥词典链接。
- 挑战模式猜中后奖励花瓣。在 3 次以内猜中奖励 2 枚花瓣，否则奖励 1 枚。同一局同时启用困难模式时，额外奖励 1 枚。
- 非超级用户两次开局的时间间隔不得少于 180 秒。对局结束或执行 `stop` 后，冷却时间重置。
- 对局状态按照会话相互隔离，并在 1 小时后过期。机器人服务重启后，对局会中断。
