# emojimix

将 2 个 Emoji 合成为 1 张 Emoji Kitchen 图片，支持随机组合与可用列表查询。

## 命令

### `emojimix`

<CommandUsage :usage="['emojimix', 'emojimix <emoji1> [<emoji2>]']" :params="['emoji1=参与合成的第一个 Emoji', 'emoji2=可省略，参与合成的另一个 Emoji']" permission="public" />

生成 2 个 Emoji 的合成图片，回复首行以 `+` 连接原 Emoji，下方附上图片。

- 省略参数：随机选取 1 对可合成的 Emoji。
- 仅传 1 个参数：随机抽取可与之合成的搭档。
- 传入 2 个参数：可用空格分隔，也可连写为 `emoji1+emoji2` 或直接相邻输入。支持多码位 Emoji（例如带肤色修饰的字符）。
- 异常提示：含非 Emoji 字符提示无效，不在支持列表内提示不受支持，2 个均可识别但无对应合成图则提示不支持该组合。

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

查询全部支持的 Emoji，或查看指定 Emoji 的可合成搭档。

- 省略参数时列出全部支持的 Emoji。
- 指定 `<emoji>` 时返回可与之合成的列表，未收录则提示不受支持。
- 结果超过 200 个时，Discord 平台每 200 个分批发送，其他平台合并为 1 条消息发出。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~emojimix list 😀' },
    { role: 'bot', parts: [{ key: 'emojimix.message.combine_supported', params: { emoji: '😀' } }, '😍🤣🥰😘😎🥳……'] },
  ]"
/>
