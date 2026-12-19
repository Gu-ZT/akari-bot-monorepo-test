# emojimix

此模块用于将 2 个 Emoji 合成为一张 Emoji Kitchen 图片，支持随机组合，也可以查询支持的 Emoji 列表。

## 命令

### `emojimix`

<CommandUsage :usage="['emojimix', 'emojimix <emoji1> [<emoji2>]']" :params="['emoji1=参与合成的第一个 Emoji', 'emoji2=可省略，参与合成的另一个 Emoji']" permission="public" />

此命令用于将 2 个 Emoji 合成为一张图片。

说明：

- 省略参数时，机器人会随机选取一对可合成的 Emoji。
- 仅提供 1 个参数时，机器人会随机选取能够与该参数合成的 Emoji。
- 提供 2 个参数时，除了使用空格分隔，也可以连写为 `emoji1+emoji2`，或直接连续输入 2 个 Emoji。
- 每个参数为单个 Emoji，支持由多个码位组成的 Emoji（例如带有肤色修饰的 Emoji）。
- 参数包含非 Emoji 字符时，机器人会提示输入的 Emoji 无效。
- 参数为 Emoji 但未收录在支持列表中时，机器人会提示对应的 Emoji 不受支持。
- 2 个 Emoji 均在支持列表中但无法组合时，机器人会提示不支持该 Emoji 组合。

返回结果的第一行为使用 `+` 连接的 2 个 Emoji，下方为合成后的图片。

示例：

<ChatExample
  :log="[
    '用户：~emojimix 😀 😍',
    '机器人：😀+😍',
    '![合成图](emojimix-example.png)',
  ]"
/>

### `emojimix list`

<CommandUsage usage="emojimix list [<emoji>]" :params="['emoji=要查询搭档的 Emoji']" permission="public" />

此命令用于列出全部支持的 Emoji，或查询可与指定 Emoji 组合的其他 Emoji。

说明：

- 省略参数时，机器人会列出全部支持的 Emoji。
- 提供 `<emoji>` 参数时，机器人会列出可与该 Emoji 组合的其他 Emoji。如果指定的 Emoji 未收录在支持列表中，机器人会提示该 Emoji 不受支持。
- 当结果超过 200 个 Emoji 时，机器人在 Discord 平台上按每 200 个一组分批发送，在其余平台则合并为一条消息发送。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~emojimix list 😀' },
    { role: 'bot', parts: [{ key: 'emojimix.message.combine_supported', params: { emoji: '😀' } }, '😍🤣🥰😘😎🥳……'] },
  ]"
/>
