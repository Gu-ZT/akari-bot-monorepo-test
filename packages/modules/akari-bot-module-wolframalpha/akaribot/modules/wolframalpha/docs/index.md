# wolframalpha

向 WolframAlpha 提交问题或公式，以结果图片或简短文本返回解答（结果采用公制单位）。

## 命令

### `wolframalpha`

<CommandUsage usage="wolframalpha <query>" :params="['query=要检索的问题或公式']" permission="public" :aliases="['wolfram', 'wa']" />

返回 WolframAlpha 渲染的结果图片。涉及 IP 地址、地理位置或身份等敏感内容时直接拦截并返回彩蛋回复。WolframAlpha 无法理解提问时会提示改用英语。

### `wolframalpha ask`

<CommandUsage usage="wolframalpha ask <question>" :params="['question=需要以简短文本回答的问题']" permission="public" :aliases="['wolfram ask', 'wa ask']" />

返回简短文本解答。敏感查询与无法理解提问的处理方式同 <CommandInline command="wolframalpha" />。
