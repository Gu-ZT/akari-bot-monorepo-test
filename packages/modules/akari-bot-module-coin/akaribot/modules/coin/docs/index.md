# coin

模拟抛掷 1 枚或多枚硬币，结果分为正面、反面与立起，各自概率由管理员配置。

## 命令

### `coin`

<CommandUsage usage="coin [<amount>]" :params="['amount=抛掷的硬币枚数，省略时为 1']" permission="public" />

抛掷指定枚数的硬币。

- 仅抛 1 枚时直接返回该枚结果。
- 全部结果一致时返回总枚数与该结果。
- 结果混杂时分别统计正面、反面与立起的数量。
- `amount` 为 `0` 时提示未抛掷硬币，小于 `0` 时提示数量无效。
- `amount` 超过管理员设置的单次上限时，提示超出上限。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~coin 3' },
    { role: 'bot', lines: [{ key: 'coin.message.mix.prompt', params: { count: 3 } }, { parts: [{ key: 'coin.message.mix.head_and_tail', params: { head: 2, tail: 1 } }, { key: 'message.end' }] }] },
  ]"
/>
