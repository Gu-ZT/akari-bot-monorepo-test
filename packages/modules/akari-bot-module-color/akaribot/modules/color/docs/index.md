# color

解析颜色代码或名称，换算为十六进制、RGB 与 HSL 3 种表示，匹配最近的 CSS 和 Material Design 颜色名称并生成色卡图片。

## 命令

### `color`

<CommandUsage usage="color [<color>]" :params="['color=颜色代码或颜色名称，省略则随机']" permission="public" :aliases="['colour']" />

省略参数时随机选取 1 种颜色。传入无法识别的格式或未收录的名称时返回错误提示。

支持的输入格式：

- CSS 颜色名称，例如 `rebeccapurple`、`cornflowerblue`。
- Material Design 颜色名称，例如 `red-500`、`bluegrey-200`。
- 3 位或 6 位十六进制色值，可省略 `#`，不区分字母大小写（例如 `#f00`、`336699`）。
- RGB 色值，支持数值 `rgb(255, 0, 0)` 与百分比 `rgb(100%, 0%, 0%)`。
- HSL 色值，支持 `hsl(0, 100%, 50%)` 与带角度单位的 `hsl(0deg, 100%, 50%)`。

CSS 与 Material Design 颜色名称均区分大小写且必须精确匹配，完整清单参见[颜色名称表](colors.md)。

输出结果以 Embed 卡片呈现，附带色卡图片、3 种色值以及 2 项颜色名称字段：

- 色值与名称表完全一致时，字段标题为“CSS 颜色名称”或“Material Design 颜色名称”。
- 未找到完全匹配时，字段标题为“最相似的 CSS 颜色名称”或“最相似的 Material Design 颜色名称”。

示例：

<ChatExample
  :log="[
    '用户：~color #ff0000',
    '机器人：HEX：`#ff0000`',
    'RGB：`rgb(255, 0, 0)`',
    'HSL：`hsl(0, 100%, 50%)`',
    '![颜色卡](color-example.png)',
  ]"
/>
