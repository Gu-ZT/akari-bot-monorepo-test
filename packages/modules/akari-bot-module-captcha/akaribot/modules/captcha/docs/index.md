# captcha

为 QQ 群聊提供按钮式入群验证。新成员进群后会被先禁止发言，并收到带 15 个选项按钮的验证消息。

验证通过即自动解除限制。作答错误或超时时默认保持禁止发言，管理员也可开启自动移出。

## 命令

### `captcha token`

<CommandUsage usage="captcha token <token> [<answer>]" :params="['token=入群验证的令牌', 'answer=所选答案，点击按钮时自动附带']" permission="public" platforms="QQBot" />

提交验证令牌与答案。点击入群消息中的按钮时，所选答案会自动附带在命令后。

- 该命令为免启用命令，未启用 `captcha` 的场景也能直接调用。
- 令牌仅限被禁止发言的成员本人使用。
- 令牌不存在、已失效、已使用或归属不符时，分别返回对应提示。

### `captcha kick`

<CommandUsage usage="captcha kick (true|false)" :params="['true|false=启用或停用验证失败或超时后移出成员']" permission="admin" platforms="QQBot|Group" />

开关验证失败或超时后的自动移出功能，默认关闭。

- 开启后，作答错误的成员会在失败提示发出 5 秒后被移出群聊。
- 超时未验证的成员同样会被移出。缺少群成员管理权限时，机器人会提醒管理员人工处理。

### `captcha timeout`

<CommandUsage usage="captcha timeout [<minutes>]" :params="['minutes=超时时长，单位为分钟，范围 1 至 10080']" permission="admin" platforms="QQBot|Group" />

查询或修改当前群聊的验证超时时间。

- 省略 `minutes` 时返回当前配置，默认为 60 分钟。
- 传入 `minutes` 时更新超时时长，取值范围为 1 至 10080 分钟（7 天）。

## 验证流程

- **入群拦截**：已通过验证或已有未完成记录的成员直接跳过。其余新成员会被禁止发言 30 天，随后收到验证按钮消息。
- **退群清理**：成员退群后，其在该群聊的未完成记录与已通过记录一并清除，下次入群需重新验证。
- **分阶段提醒**：机器人每分钟巡检 1 次待验证记录，在耗尽超时时间的 10%、50% 与 90% 节点发送提醒。
- **超时处理**：超过时限仍未验证的记录会标记为超时失效。若当前群开启了自动移出，机器人会尝试移出成员并发送通知。

验证题目包含 2 种模式：

- 数字模式（默认）：随机抽取 1 至 100 的数字作为题目，附带 15 个不重复数字按钮（含正确答案），每行 3 个。
- 表情模式：先发 1 张手持物品的表情图片，再附 15 个物品名称按钮。素材不足 15 张时自动回退至数字模式。

## 交互预览

### 数字模式

<ChatExample
  caption="数字模式：点击“64”通过验证。点击其他数字进入失败提示。示例仅展示部分按钮，实际生成 15 个数字。"
  :one-shot="true"
  :messages="[
    { role: 'bot', parts: ['@Akaribot: NextsTep ', { key: 'captcha.message.challenge', params: { answer: 64, command: '~captcha token ds6C9qzHsTvQnZ2NF_I9t3KX', minutes: 60 } }], markdown: true },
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
    { role: 'bot', parts: ['@Akaribot: NextsTep ', { key: 'captcha.message.emote_welcome' }, { key: 'captcha.message.emote_challenge', params: { bot_name: { key: 'bot_name' }, command: '~captcha token 49yqgZw-4xWRhfPHh9Q-N8UI', minutes: 60 } }], markdown: true },
  ]"
  :buttons="[
    { label: { key: 'captcha.emote.microphone' }, reply: { key: 'token.message.success' } },
    { label: { key: 'captcha.emote.popcorn' }, reply: { key: 'token.message.incorrect' } },
    { label: { key: 'captcha.emote.button' }, reply: { key: 'token.message.incorrect' } },
    { label: { key: 'captcha.emote.knife_and_fork' }, reply: { key: 'token.message.incorrect' } },
    { label: { key: 'captcha.emote.guitar' }, reply: { key: 'token.message.incorrect' } },
  ]"
/>
