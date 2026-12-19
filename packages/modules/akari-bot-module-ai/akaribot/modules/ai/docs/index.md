# ai

此模块可以调用大语言模型完成多轮对话、网页检索与图片生成。调用费用按模型单价换算为花瓣后扣除。

可用的模型与图片生成服务由管理员配置。未配置可用模型时，执行相关命令会提示模型无效或无可用模型。

## 命令

### `ai`

<CommandUsage :usage="['ai', 'ai [<prompt>] [--ctx <turn_id>] [--llm <llm>] [--no-tools]']" :params="['prompt=发给大语言模型的提问', 'turn_id=要延续的对话轮次 ID', 'llm=要使用的大语言模型']" permission="public" :options="[{flag: '--ctx', desc: '指定要延续的对话轮次 ID。'}, {flag: '--llm', desc: '指定使用的大语言模型。'}, {flag: '--no-tools', desc: '禁止大语言模型调用工具。'}]" />

此命令用于与大语言模型对话。省略提问时，机器人会等待下一条消息作为提问。

说明：

- 每条回复末尾附带轮次 ID 与续接命令，上下文窗口有效期为 900 秒。
- 非超级用户的 2 次调用间隔不少于 10 秒。超级用户免除花瓣扣除，无调用冷却限制。

### `ai llm list`

<CommandUsage usage="ai llm list [--price]" permission="public" :options="[{flag: '--price', desc: '同时显示具体价格信息。'}]" />

此命令用于查看支持的大语言模型列表。

### `ai llm price`

<CommandUsage usage="ai llm price <llm>" :params="['llm=要查询价格的大语言模型']" permission="public" />

此命令用于查看指定大语言模型的花瓣价格。

### `ai llm set`

<CommandUsage usage="ai llm set <llm>" :params="['llm=要设为默认的大语言模型']" permission="admin" />

此命令用于设置当前场景默认的大语言模型。

### `ai llm instruct`

<CommandUsage usage="ai llm instruct [<instructions>]" :params="['instructions=自定义提示词内容']" permission="public" />

此命令用于设置大语言模型的自定义提示词。省略参数时清除已设置的内容。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~ai llm instruct 用简体中文回答' },
    { role: 'bot', key: 'ai.message.llm.instruct.set.success' },
    { role: 'user', text: '~ai llm instruct' },
    { role: 'bot', key: 'ai.message.llm.instruct.clear.success' },
  ]"
/>

### `ai llm persona`

<CommandUsage usage="ai llm persona (true|false)" :params="['true|false=启用或停用人格化']" permission="public" />

此命令用于设置是否启用人格化，效果因模型而异。仅当人格提示词文件存在时才注册此命令。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~ai llm persona true' },
    { role: 'bot', key: 'ai.message.llm.persona.enable' },
  ]"
/>
