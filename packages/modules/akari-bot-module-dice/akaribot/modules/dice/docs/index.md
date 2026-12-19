# dice

此模块用于按照表达式投掷骰子，并可按目标值（DC）判定成功或失败。支持的骰子类型包括标准骰、奖励骰与惩罚骰、FATE 骰（Fudge 骰），以及 World of Darkness 与 Double Cross 骰池。

## 命令

### `dice`

<CommandUsage :usage="['dice', 'dice <dices> [<dc>]']" :params="['dices=骰子投掷表达式', 'dc=判定成功的目标值']" permission="public" :aliases="['rd', 'roll']" />

此命令用于投掷骰子。未提供参数时，机器人会投掷 1 枚当前会话的默认骰子。使用无参数投掷前，需要先由管理员执行 <CommandInline command="dice set" /> 设置默认面数。

传入 `<dices>` 时按表达式投掷，`<dc>` 为可选的判定目标值。表达式支持以下写法：

- `XdY`：投掷 X 枚 Y 面骰，`D%` 等同于 `D100`。使用 `XdYKn` 时选取最高的 n 枚求和，使用 `XdYQn` 时选取最低的 n 枚求和。
- `n#表达式`：重复投掷 n 次，若 n 超出上限则返回超出范围的错误提示。
- `nAvKzQwMy` 与 `nCvMy`：分别为 World of Darkness 骰池与 Double Cross 骰池。
- `B` 与 `P`：分别表示奖励骰与惩罚骰，以额外投掷的十位骰与 D100 的个位组成候选值。奖励骰选取最小值，惩罚骰选取最大值。
- `F` 与 `nDF`：FATE 骰（Fudge 骰），每枚等概率产生 `-`、`0`、`+`，结果为点数总和。
- 数学运算与函数：支持加减乘除、括号，以及 `abs`、`sqrt`、`floor`、`factorial` 等数学函数。

完整语法、示例与输出标记参见[表达式详解](expressions.md)。

多次投掷且指定 DC 时，回复末尾会汇总成功与失败的次数。投掷次数与骰子项数的乘积低于管理员配置的明细上限时，回复会展示投掷明细。达到上限时，回复仅展示每项结果。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~dice 2d6' },
    { role: 'bot', lines: [{ key: 'dice.message.output' }, '2d6=(2D6=[4+5]=9)=9'] },
  ]"
/>

### `dice set`

<CommandUsage usage="dice set <sides>" :params="['sides=会话默认骰子的面数']" permission="admin" :aliases="['rd set', 'roll set']" />

此命令用于设置默认骰子面数，仅对当前会话生效。

说明：

- 传入大于 1 的整数时，机器人会将其保存为默认面数。
- 传入 `0` 时，机器人会清除当前默认面数。
- 传入其他数值时，机器人会返回面数无效的提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~dice set 20' },
    { role: 'bot', key: 'dice.message.set.success', params: { sides: 20 } },
  ]"
/>

### `dice rule`

<CommandUsage usage="dice rule (forward|reverse)" :params="['forward|reverse=DC 判定方向，forward 为正向，reverse 为反向']" permission="admin" :aliases="['rd rule', 'roll rule']" />

此命令用于设置当前会话的 DC 判定方向。

说明：

- 默认规则为 `forward`，投掷结果大于或等于 DC 即判定为成功。
- 规则为 `reverse` 时，投掷结果小于或等于 DC 即判定为成功。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~dice rule reverse' },
    { role: 'bot', key: 'dice.message.rule.reverse' },
  ]"
/>
