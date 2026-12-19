# nintendo-err

离线解析任天堂系列主机的错误代码、支持代码与结果代码，返回对应模块、摘要与说明，已收录官方支持页面时附带链接。

## 命令

### `nintendo-err`

<CommandUsage usage="nintendo-err <err_code>" :params="['err_code=报错码或结果码']" permission="public" :aliases="['nintendo_err', 'err']" />

支持的代码格式：

- 3DS 与 2DS 的支持代码（例如 `002-0102`）与结果代码。
- Wii U 的支持代码（例如 `102-2811`）与结果代码。
- Switch 错误代码（例如 `2002-4153`），以及带或不带 `0x` 前缀的十六进制值。
- Switch 的 `2-BBBBB-CCCC` 应用错误代码，仅识别模块与说明，跳过十六进制转换。

解析规则：

- 输入先截断至 16 个字符，未带 `0x` 前缀的有效十六进制值统一补齐为 `0x` 开头。
- `0xdeadbeef`、`0xdeadbabe` 与 `0x8badf00d` 为彩蛋代码，直接返回固定文案。
- 解析成功时以嵌入卡片展示标题、补充说明与字段，无法识别或不属于受支持主机时提示代码无效。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~nintendo-err 011-3021' },
    {
      role: 'bot',
      lines: [
        '011-3021 (Nintendo 2DS/3DS)',
        {
          key: 'message.colon',
          params: {
            name: { key: 'nintendo_err.message.field.category' },
            value: 'eshop (website?)',
          },
        },
        {
          key: 'message.colon',
          params: {
            name: { key: 'nintendo_err.message.field.description' },
            value: '无法在eShop找到这个应用（错误的区域或者这个东西就根本不存在）',
          },
        },
      ],
    },
  ]"
/>
