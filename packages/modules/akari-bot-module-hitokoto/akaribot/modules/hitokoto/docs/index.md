# hitokoto

此模块用于从一言服务获取随机句子，支持按类型筛选。机器人返回句子正文、作者与出处，并附带一言主页链接。在繁体中文会话中，机器人会自动将正文与出处转换为繁体中文。

## 命令

### `hitokoto`

<CommandUsage usage="hitokoto [<msg_type>]" :params="['msg_type=句子类型代码 a 至 l']" permission="public" :aliases="['htkt', 'yiyan']" />

此命令用于获取单条句子。省略类型参数时，机器人随机选择句子类型。

类型代码的取值范围为 `a` 到 `l`，各代码对应的类别由一言服务定义。传入超出取值范围的代码时，机器人返回类型无效的提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~hitokoto k' },
    { role: 'bot', lines: ['忘情不如情忘，绝念不如念绝。', '——王常月「有缘」', { parts: [{ key: 'hitokoto.message.type' }, { key: 'hitokoto.message.type.k' }] }] },
  ]"
/>
