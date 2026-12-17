# emojimix

此模块用于将 2 个 Emoji 合成为一张 Emoji Kitchen 图片，也支持随机选取一对 Emoji 合成，或列出特定 Emoji 支持组合的全部对象。

## 命令

### `emojimix`

<CommandUsage :usage="['emojimix', 'emojimix <emoji1> [<emoji2>]']" :params="['emoji1=参与合成的第一个 Emoji', 'emoji2=可省略，参与合成的另一个 Emoji']" permission="public" />

此命令用于将 2 个 Emoji 合成为一张图片。

说明：

- 省略参数时随机选取一对能够合成的 Emoji。仅提供 1 个参数时，随机选取能够与其合成的 Emoji。提供 2 个参数时，也可以连写为 `emoji1+emoji2`。
- 参数为单个 Emoji 或多个码位组成的序列（例如带有肤色修饰的 Emoji）。
- 参数中存在非 Emoji 字符时返回无效的 Emoji 提示，提示中不列出这些字符。参数为 Emoji 但未收录在支持列表中时返回不受支持的提示，并列出对应 Emoji。
- 组合存在但图片缺失时返回未找到图片的提示。

返回结果的第一行为“左 Emoji + 右 Emoji”，下方为合成生成的图片。

<ChatExample
  :log="[
    '用户：~emojimix 😀 😍',
    '机器人：😀+😍',
    '![合成图](emojimix-example.png)',
  ]"
/>

### `emojimix list`

<CommandUsage usage="emojimix list [<emoji>]" :params="['emoji=要查询搭档的 Emoji']" permission="public" />

此命令用于列出全部支持的 Emoji，或列出指定 Emoji 支持组合的对象。当结果较长时，机器人在 Discord 平台上按照每 200 个一组分批发送，在其余平台则合并为一条消息发送。

<ChatExample
  :messages="[
    { role: 'user', text: '~emojimix list 😀' },
    { role: 'bot', parts: [{ key: 'emojimix.message.combine_supported', params: { emoji: '😀' } }, '😍🤣🥰😘😎🥳……'] },
  ]"
/>
