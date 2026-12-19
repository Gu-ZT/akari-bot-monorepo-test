# hitokoto

从一言服务随机抽取 1 条句子，支持按类型筛选。返回正文、作者、出处、类型以及一言主页链接。在繁体中文会话中会自动把正文、作者与出处转为繁体中文。

## 命令

### `hitokoto`

<CommandUsage usage="hitokoto [<msg_type>]" :params="['msg_type=句子类型代码 a 至 l']" permission="public" :aliases="['htkt', 'yiyan']" />

获取单条一言句子。

- 省略 `<msg_type>` 时不限类型随机抽取。
- 指定类型代码时取值范围为 `a` 到 `l`，各类别定义以一言服务为准。
- 代码越界时返回类型无效提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~hitokoto k' },
    { role: 'bot', lines: ['忘情不如情忘，绝念不如念绝。', '——王常月「有缘」', { parts: [{ key: 'hitokoto.message.type' }, { key: 'hitokoto.message.type.k' }] }] },
  ]"
/>
