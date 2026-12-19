# mkey

根据主机类型、日期与确认代码，离线计算任天堂系列主机的监护管理万能密码。计算 Switch 密码时还需传入主机 ID。

## 命令

### `mkey`

<CommandUsage usage="mkey <device> <month> <day> <inquiry_num> [<device_id>]" :params="['device=主机类型，如 3ds 或 switch', 'month=月份，取值 1 至 12', 'day=日期，取值 1 至 31', 'inquiry_num=6、8 或 10 位确认代码', 'device_id=Switch 的 16 位主机 ID']" permission="public" />

参数说明（输入不区分大小写，格式不符或超出范围时返回错误提示）：

- `device`：`3ds`（Nintendo 3DS）、`dsi`（Nintendo DSi）、`wii`（Wii）、`wiiu`（Wii U）或 `switch`（Nintendo Switch）。
- `month`、`day`：取值范围分别为 1 到 12、1 到 31。
- `inquiry_num`：6、8 或 10 位十进制确认代码。
- `device_id`：仅在 `device` 为 `switch` 时必填，按 16 位十六进制字符串解析。

确认代码位数与适用机型、输出长度对应如下：

- 6 位确认代码：仅适用于 Switch，输出 8 位密码。
- 8 位确认代码：仅适用于 3DS、DSi、Wii 与 Wii U，输出 5 位密码。
- 10 位确认代码：适用于 3DS、Wii U（输出 5 位密码）与 Switch（输出 8 位密码）。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~mkey 3ds 1 1 12345678' },
    { role: 'bot', key: 'mkey.message.result', params: { result: '64838' } },
  ]"
/>
