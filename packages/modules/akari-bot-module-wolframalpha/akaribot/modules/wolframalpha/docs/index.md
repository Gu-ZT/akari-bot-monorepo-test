# wolframalpha

此模块用于将问题或公式提交至 WolframAlpha，以结果图片或简短文本返回解答。返回结果采用公制单位。

## 命令

### `wolframalpha`

<CommandUsage usage="wolframalpha <query>" :params="['query=要检索的问题或公式']" permission="public" :aliases="['wolfram', 'wa']" />

此命令用于将问题或公式提交至 WolframAlpha，以结果图片形式返回解答。

说明：

- 若查询涉及 IP 地址、地理位置或身份等敏感内容，机器人会直接拦截并返回彩蛋回复。
- 若 WolframAlpha 无法理解你的问题，机器人会提示你尝试使用英语提问。

### `wolframalpha ask`

<CommandUsage usage="wolframalpha ask <question>" :params="['question=需要以简短文本回答的问题']" permission="public" :aliases="['wolfram ask', 'wa ask']" />

此命令用于将问题提交至 WolframAlpha，以简短文本形式返回解答。遇到敏感查询或 WolframAlpha 无法理解问题时，机器人的处理方式与 <CommandInline command="wolframalpha" /> 命令相同。
