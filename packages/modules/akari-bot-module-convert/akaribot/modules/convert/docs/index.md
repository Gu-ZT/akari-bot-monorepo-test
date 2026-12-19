# convert

换算长度、质量、面积、体积、速度、温度等常见物理量单位，回复中同时列出原值与换算结果。

## 命令

### `convert`

<CommandUsage usage="convert <from_val> <to_unit>" :params="['from_val=带单位的数值，如 100km', 'to_unit=目标单位，如 m']" permission="public" :aliases="['conv', 'unit']" />

将带单位的数值转换为目标单位。

- `<from_val>` 的数值与单位需连写，`<to_unit>` 仅填目标单位（例如 <CommandInline command="convert 100km m" />）。
- 表达式与单位名称区分大小写，例如 `mm`（毫米）不同于 `Mm`（兆米）。
- 无法解析、量纲不匹配或单位未识别时，统一返回换算失败提示。

示例：

<ChatExample
  :log="[
    '用户：~convert 1h min',
    '机器人：1 h = 60 min',
  ]"
/>
