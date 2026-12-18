# dice

此模块用于按照表达式投掷骰子，支持标准骰、奖励与惩罚骰、World of Darkness 与 Double Cross 骰池、Fudge 骰，并支持按照目标值（DC）判定成功或失败。

## 命令

### `dice`

<CommandUsage :usage="['dice', 'dice <dices> [<dc>]']" :params="['dices=骰子投掷表达式', 'dc=判定成功的目标值']" permission="public" :aliases="['rd', 'roll']" />

此命令用于投掷骰子。未提供参数时，机器人投掷 1 枚会话默认骰子，使用前需要先由管理员执行 `~dice set` 设置默认面数。

传入 `<dices>` 时按表达式投掷，`<dc>` 为可选的判定目标值。表达式支持以下写法：

- `XdY`：投掷 X 枚 Y 面骰，`D%` 等同于 `D100`。`XdYKn` 选取最高的 n 枚求和，`XdYQn` 选取最低的 n 枚求和。
- `n#表达式`：重复投掷 n 次，n 超出上限时返回取值范围错误。
- `nAvKzQwMy` 与 `nCvMy`：分别为 World of Darkness 骰池与 Double Cross 骰池。
- `B` 与 `P`：分别生成奖励骰与惩罚骰，以 D100 的个位作为候选值的十位。奖励骰选取最小值，惩罚骰选取最大值。
- `F` 与 `nDF`：Fudge 骰，每枚等概率产生 `-`、`0`、`+`，结果为点数总和。
- 数学运算与函数：支持加减乘除、括号，以及 `abs`、`sqrt`、`floor`、`factorial` 等数学函数。

完整语法、示例与输出标记参见[表达式详解](expressions.md)。

多次投掷且指定 DC 时，回复末尾会汇总成功与失败的次数。投掷次数与骰子项数的乘积低于管理员配置的明细上限时展示投掷明细，达到上限时仅展示每项结果。

<ChatExample
  :messages="[
    { role: 'user', text: '~dice 2d6' },
    { role: 'bot', lines: [{ key: 'dice.message.output' }, '2d6=(2D6=[4+5]=9)=9'] },
  ]"
/>

### `dice set`

<CommandUsage usage="dice set <sides>" :params="['sides=会话默认骰子的面数']" permission="admin" :aliases="['rd set', 'roll set']" />

此命令用于设置当前会话的默认骰子面数。面数大于 1 时保存为会话默认值，`0` 表示清除默认值，其余取值返回面数无效的提示。该设置仅对当前会话生效。

<ChatExample
  :messages="[
    { role: 'user', text: '~dice set 20' },
    { role: 'bot', key: 'dice.message.set.success', params: { sides: 20 } },
  ]"
/>

### `dice rule`

<CommandUsage usage="dice rule (forward|reverse)" :params="['forward|reverse=DC 判定方向，forward 为正向，reverse 为反向']" permission="admin" :aliases="['rd rule', 'roll rule']" />

此命令用于设置当前会话的 DC 判定方向。默认规则为 `forward`，结果大于或等于 DC 即判定为成功。设为 `reverse` 后，结果小于或等于 DC 即判定为成功。

<ChatExample
  :messages="[
    { role: 'user', text: '~dice rule reverse' },
    { role: 'bot', key: 'dice.message.rule.reverse' },
  ]"
/>
