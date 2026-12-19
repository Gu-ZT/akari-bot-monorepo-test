# chemical-code

生成化合物结构图，让玩家根据图示猜测分子式。经典模式下答错会给出元素组成提示，答对按模式发放花瓣。

## 命令

### `chemical-code`

<CommandUsage :usage="['chemical-code', 'chemical-code <pcid>']" :params="['pcid=PubChem 化合物编号，0 为随机']" permission="public" :aliases="['chemical_code', 'cc', 'chemicalcode', 'ccode']" />

开启 1 局经典模式的猜分子式对局。

- 省略参数或传入 `0` 时随机出题，答对奖励 1 个花瓣。
- 传入正整数 PubChem 化合物编号（CID）时按指定化合物出题，答对无花瓣奖励。
- 传入负数时提示 ID 无效。
- 对应 CID 缺乏有效数据或请求超时时，提示获取题目失败。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~chemical-code 962' },
    { role: 'bot', lines: [{ key: 'chemical_code.message', params: { times: 2 } }, '![结构图](chemical-code-example.png)'] },
    { role: 'user', text: 'H2O' },
    { role: 'bot', key: 'chemical_code.message.correct' },
  ]"
/>

### `chemical-code captcha`

<CommandUsage usage="chemical-code captcha" permission="public" :aliases="['cca', 'chemical_captcha', 'chemicalcaptcha', 'ccaptcha']" />

开启验证码模式随机出题。仅接受 1 次作答，答对奖励 2 个花瓣，答错直接结束并公布答案。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~chemical-code captcha' },
    { role: 'bot', key: 'chemical_code.message.captcha' },
    { role: 'user', text: 'H2O' },
    { role: 'bot', key: 'chemical_code.message.correct' },
  ]"
/>

### `chemical-code stop`

<CommandUsage usage="chemical-code stop" permission="public" />

提前结束当前对局并公布答案。当前会话无对局时返回对应提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~chemical-code stop' },
    { role: 'bot', key: 'chemical_code.stop.message', params: { answer: 'H2O' } },
  ]"
/>

## 对局规则

出题消息附带 PubChem CID。判定时严格比对分子式，区分大小写与元素顺序（除 C、H 外按字母表顺序排列，例如 `CHBrClF`）。

经典模式下，纯英文字母与数字组成的回复会被解析为分子式，并按偏差给出 5 类提示：

- 原子总数偏差过大
- 元素顺序不正确
- 缺少元素
- 元素数量不符
- 元素组成已接近正确答案

时间与会话限制：

- 经典模式自发题起计时，每 30 个原子计 1 分钟，最低 2 分钟。超时后自动结束并公布答案。
- 已有运行中对局的会话无法重复开局，再次执行出题命令会返回运行中提示。
- 对局按会话隔离，闲置 1 小时后自动过期，重启服务会中断当前对局。
