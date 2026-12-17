# captcha

此模块用于通过按钮验证码验证新加入 QQ 群聊的成员。新成员入群时，机器人会先禁止该成员发言，再发送包含 15 个选项的按钮消息要求完成验证。

验证通过后，机器人自动解除禁止发言。若成员作答错误或验证超时，机器人会保持禁止发言状态，交由群管理员处理。

## 命令

### `captcha token`

<CommandUsage usage="captcha token <token> [<answer>]" :params="['token=入群验证的令牌', 'answer=所选答案，点击按钮时自动附带']" permission="public" platforms="QQBot" />

此命令用于提交入群验证的令牌。点击入群消息的按钮时，所选答案会随命令一并提交。

- 此命令是 `captcha` 的免启用命令，场景未启用 `captcha` 模块时也能直接执行。
- 验证码仅限被禁止发言的成员本人使用。
- 若令牌不存在、已被使用或不属于发送者，机器人会返回对应提示。

## 验证流程

- 新成员入群时，已通过验证的成员不会重复触发验证。其他成员会被禁止发言 30 天，并收到包含验证按钮的消息。若已有未完成的验证记录，则不重新发送。
- 成员退出群聊后，机器人会清除该成员在本群的未完成验证记录与已通过记录。再次入群需要重新验证。

题目默认为 1 至 100 的随机数字。按钮中列出包含正确答案的 15 个不重复数字，每行 3 个。

表情模式下，机器人先发送一张“手持物品”的表情图片，按钮则列出 15 个表情名称。表情素材少于 15 张时，回退至数字题目。

## 交互预览

### 数字模式

<ChatExample
  caption="数字模式：点击“64”通过验证。点击其他数字进入失败提示。示例仅展示部分按钮，实际生成 15 个数字。"
  :one-shot="true"
  :messages="[
    { role: 'bot', parts: ['@Akaribot: NextsTep ', { key: 'captcha.message.challenge', params: { answer: 64, command: '~captcha token ds6C9qzHsTvQnZ2NF_I9t3KX' } }], markdown: true },
  ]"
  :buttons="[
    { label: '42', reply: { key: 'token.message.incorrect' } },
    { label: '60', reply: { key: 'token.message.incorrect' } },
    { label: '64', reply: { key: 'token.message.success' } },
    { label: '14', reply: { key: 'token.message.incorrect' } },
    { label: '98', reply: { key: 'token.message.incorrect' } },
  ]"
/>

### 表情模式

<ChatExample
  caption="表情模式：先发送手持物品的表情，再发送物品名称按钮。点击“麦克风”通过验证。示例仅展示部分按钮，实际生成 15 个名称。"
  :one-shot="true"
  :messages="[
    { role: 'bot', text: '![小可手持麦克风](microphone.gif){natural}' },
    { role: 'bot', parts: ['@Akaribot: NextsTep ', { key: 'captcha.message.emote_welcome' }, { key: 'captcha.message.emote_challenge', params: { bot_name: '小可', command: '~captcha token 49yqgZw-4xWRhfPHh9Q-N8UI' } }], markdown: true },
  ]"
  :buttons="[
    { label: { key: 'captcha.emote.microphone' }, reply: { key: 'token.message.success' } },
    { label: { key: 'captcha.emote.popcorn' }, reply: { key: 'token.message.incorrect' } },
    { label: { key: 'captcha.emote.button' }, reply: { key: 'token.message.incorrect' } },
    { label: { key: 'captcha.emote.knife_and_fork' }, reply: { key: 'token.message.incorrect' } },
    { label: { key: 'captcha.emote.guitar' }, reply: { key: 'token.message.incorrect' } },
  ]"
/>
