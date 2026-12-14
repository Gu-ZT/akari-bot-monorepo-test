# nintendo-err

此模块可以解析任天堂系列主机的错误代码与结果代码，返回对应的模块、摘要与说明。若已收录官方支持页面，结果还会一并附带对应链接。

## 命令

### `nintendo-err`

<CommandUsage usage="nintendo-err <err_code>" :params="['err_code=报错码或结果码']" permission="public" :aliases="['nintendo_err', 'err']" />

此命令用于解析任天堂系列主机的错误代码或结果代码。`<err_code>` 接受 3DS 与 2DS 支持代码、Wii U 支持代码与结果代码、Switch 错误代码与 `2-BBBBB-CCCC` 应用错误代码。

支持的输入形式：

- 3DS 与 2DS 的支持代码，形如 `002-0102`。
- Wii U 的支持代码与结果代码。
- Switch 的错误代码，形如 `2002-4153`，也接受以 `0x` 开头或省略 `0x` 前缀的十六进制值。
- Switch 的 `2-BBBBB-CCCC` 应用错误代码，仅识别模块与说明，不执行十六进制转换。

命令会先将输入截断至 16 个字符。省略 `0x` 前缀的有效十六进制输入会统一格式化为以 `0x` 开头的形式。输入 `0xdeadbeef`、`0xdeadbabe` 或 `0x8badf00d` 三个彩蛋代码时，机器人会直接返回固定文案，不进入解析流程。

解析成功时，机器人以嵌入卡片回复标题、补充说明与相关字段。输入无法识别或不属于受支持的主机时，机器人返回无效代码的提示。

<ChatExample
  :log="[
    '用户：~nintendo-err 011-3021',
    '机器人：011-3021 (Nintendo 2DS/3DS)',
    '分类：eshop (website?)',
    '描述：无法在eShop找到这个应用（错误的区域或者这个东西就根本不存在）',
  ]"
/>
