# nbnhhsh

猜测文本中的拼音首字母缩写含义（如 `yyds`、`xswl`），返回词库收录的释义或候选猜测。

## 命令

### `nbnhhsh`

<CommandUsage usage="nbnhhsh <term>" :params="['term=含有拼音首字母缩写的文本']" permission="public" />

匹配成功时以输入文本的小写形式开头，按结果类型输出：

- 明确释义：以顿号分隔各条释义。
- 候选猜测：以“有可能是：”开头，并以顿号分隔各条候选。
- 无匹配结果：提示未匹配到拼音首字母缩写。

释义发送前会经过内容安全检查，不合规内容替换为 `[REDACTED:原因]`。

示例：

<ChatExample
  :log="[
    '用户：~nbnhhsh u1s1',
    '机器人：u1s1',
    '有一说一',
  ]"
/>
