# exchange-rate

按当日汇率换算货币并返回当前日期。除命令调用外，也可直接发送“金额 源货币 兑 目标货币”触发。

## 命令

### `exchange-rate`

<CommandUsage usage="exchange-rate <base> <target>" :params="['base=金额与源货币代码，金额可省略', 'target=目标货币代码']" permission="public" :aliases="['exchange_rate', 'exchangerate', 'exchange', 'excr']" />

按当日汇率换算指定金额。

- `<base>` 为金额拼接源货币代码，`<target>` 为目标货币代码（例如 `100USD CNY`）。
- 省略金额时按 1 计算。命令截取 `<base>` 末尾 3 位作为源货币代码，并将源、目标货币代码统一转为大写。
- 金额非有效数字或小于等于 0 时分别返回对应错误提示。
- 源货币或目标货币不受支持时，提示中会列出对应代码。

## 正则触发

发送“金额 源货币 兑 目标货币”格式消息即可自动换算（例如 `100 usd 兑 cny`），金额省略时按 1 计算。

兑换词支持“兑”“换”“兌”“換”，各部分之间可省略空格。源货币与目标货币相同时直接忽略。
