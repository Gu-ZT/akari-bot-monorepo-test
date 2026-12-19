# dice

按表达式投掷骰子，并可选目标值（DC）判定成败。涵盖标准骰、奖惩骰、FATE 骰（Fudge 骰）以及 World of Darkness 与 Double Cross 骰池。

## 命令

### `dice`

<CommandUsage :usage="['dice', 'dice <dices> [<dc>]']" :params="['dices=骰子投掷表达式', 'dc=判定成功的目标值']" permission="public" :aliases="['rd', 'roll']" />

无参数时投掷 1 枚当前会话的默认骰子，前提是管理员已通过 <CommandInline command="dice set" /> 设定默认面数。

传入 `<dices>` 时按表达式投掷，常用写法概览：

- `XdY`：投掷 X 枚 Y 面骰，`D%` 等同 `D100`。加 `Kn` 取最高 n 枚，加 `Qn` 取最低 n 枚。
- `n#表达式`：重复投掷 n 次，超过上限会报错。
- `nAvKzQwMy` 与 `nCvMy`：World of Darkness 与 Double Cross 骰池。
- `B` 与 `P`：奖励骰与惩罚骰，用额外十位骰替换 D100 十位构成候选值，分别取最小与最大。
- `F` 与 `nDF`：FATE 骰（Fudge 骰），每枚等概率产出 `-`、`0`、`+` 并求和。
- 数学运算与函数：支持四则运算、括号及 `abs`、`sqrt`、`floor`、`factorial` 等函数。

完整语法、标记说明与示例参见[表达式详解](expressions.md)。

多次投掷并指定 DC 时，末尾会汇总成功与失败次数。投掷次数乘以骰子项数低于明细上限时展示明细，达到上限后仅输出每项结果。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~dice 2d6' },
    { role: 'bot', lines: [{ key: 'dice.message.output' }, '2d6=(2D6=[4+5]=9)=9'] },
  ]"
/>

### `dice set`

<CommandUsage usage="dice set <sides>" :params="['sides=会话默认骰子的面数']" permission="admin" :aliases="['rd set', 'roll set']" />

修改当前会话的默认骰子面数。

- 大于 1 的整数：保存为默认面数。
- `0`：清除默认面数。
- 其他值：提示面数无效。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~dice set 20' },
    { role: 'bot', key: 'dice.message.set.success', params: { sides: 20 } },
  ]"
/>

### `dice rule`

<CommandUsage usage="dice rule (forward|reverse)" :params="['forward|reverse=DC 判定方向，forward 为正向，reverse 为反向']" permission="admin" :aliases="['rd rule', 'roll rule']" />

切换当前会话的 DC 判定方向。

- `forward`（默认）：结果大于或等于 DC 为成功。
- `reverse`：结果小于或等于 DC 为成功。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~dice rule reverse' },
    { role: 'bot', key: 'dice.message.rule.reverse' },
  ]"
/>
