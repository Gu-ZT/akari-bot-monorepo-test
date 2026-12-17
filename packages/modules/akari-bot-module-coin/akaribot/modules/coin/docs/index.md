# coin

此模块可以抛掷一枚或多枚硬币。每次抛掷的结果为正面、反面或立起，各种结果的出现概率取决于配置的对应权重。

## 命令

### `coin`

<CommandUsage usage="coin [<amount>]" :params="['amount=抛掷的硬币枚数，省略时为 1']" permission="public" />

此命令用于抛掷指定枚数的硬币。

说明：

- `amount` 为 `0` 时返回“你抛了个空气，什么也没发生……”。
- `amount` 小于 `0` 时返回“无效的硬币数量”。
- `amount` 大于单次上限时返回“你最多仅能抛 N 枚硬币”。单次上限由管理员配置。
- 仅抛掷 1 枚时，直接返回该枚硬币的结果。
- 全部硬币结果均相同时，返回总枚数与该结果。
- 出现多种结果时，分别统计正面、反面与立起的数量。

<ChatExample
  :messages="[
    { role: 'user', text: '~coin 3' },
    { role: 'bot', lines: [{ key: 'coin.message.mix.prompt', params: { count: 3 } }, { parts: [{ key: 'coin.message.mix.head_and_tail', params: { head: 2, tail: 1 } }, { key: 'message.end' }] }] },
  ]"
/>
