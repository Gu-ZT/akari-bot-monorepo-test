# wolframalpha

此模块用于将问题或算式提交至 WolframAlpha，以结果图片或简短文本返回解答。返回结果默认采用公制单位。

## 命令

### `wolframalpha`

<CommandUsage usage="wolframalpha <query>" :params="['query=要检索的问题或公式']" permission="public" :aliases="['wolfram', 'wa']" />

此命令用于将问题或算式提交至 WolframAlpha，以结果图片形式返回解答。若查询涉及 IP、地理位置或身份等敏感内容，此命令会直接拦截并返回彩蛋回复。若接口无法理解问题，此命令会提示改用英语提问。

### `wolframalpha ask`

<CommandUsage usage="wolframalpha ask <question>" :params="['question=需要以简短文本回答的问题']" permission="public" :aliases="['wolfram ask', 'wa ask']" />

此命令用于将问题提交至 WolframAlpha，以简短文本形式返回解答。敏感查询与无法理解问题时的处理方式与 `wolframalpha` 相同。
