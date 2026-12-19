# convert

此模块用于换算物理量单位，支持长度、质量、面积、体积、速度、温度等常见量纲。机器人会在回复中同时列出原始物理量与换算结果。

## 命令

### `convert`

<CommandUsage usage="convert <from_val> <to_unit>" :params="['from_val=带单位的数值，如 100km', 'to_unit=目标单位，如 m']" permission="public" :aliases="['conv', 'unit']" />

此命令用于将包含单位的数值换算为目标单位。

说明：

- `<from_val>` 中的数值与单位需要连写，`<to_unit>` 仅用于指定目标单位，例如 <CommandInline command="convert 100km m" />。
- 表达式与单位名称均区分大小写，例如 `mm`（毫米）与 `Mm`（兆米）表示不同单位。
- 表达式无法解析、量纲不匹配或单位无法识别时，此命令统一返回换算失败的提示。

示例：

<ChatExample
  :log="[
    '用户：~convert 1h min',
    '机器人：1 h = 60 min',
  ]"
/>
