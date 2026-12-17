# mkey

此模块用于计算任天堂系列主机的监护管理万能密码。密码通过主机类型、日期与确认代码计算得出。

## 命令

### `mkey`

<CommandUsage usage="mkey <device> <month> <day> <inquiry_num> [<device_id>]" :params="['device=主机类型，如 3ds 或 switch', 'month=月份，取值 1 至 12', 'day=日期，取值 1 至 31', 'inquiry_num=6、8 或 10 位确认代码', 'device_id=Switch 的 16 位主机 ID']" permission="public" />

此命令用于计算监护管理万能密码。`device` 不区分大小写，可选值包含：

- `3ds`：Nintendo 3DS
- `dsi`：Nintendo DSi
- `wii`：Wii
- `wiiu`：Wii U
- `switch`：Nintendo Switch

其余参数说明如下：

- `month` 取值范围为 1 到 12，`day` 取值范围为 1 到 31，取值越界时返回对应的错误提示。
- `inquiry_num` 为 6、8 或 10 位十进制确认代码，长度不符时返回错误提示。
- 选择 `switch` 时必须提供 `device_id`，该参数按 16 位十六进制字符串解析。缺少 `device_id` 时返回缺少主机 ID 的提示。

不同长度确认代码对应的适用机型与密码长度如下：

- 6 位确认代码：仅适用于 Switch，计算得出 8 位密码。
- 8 位确认代码：适用于 3DS、DSi、Wii 与 Wii U，计算得出 5 位密码。
- 10 位确认代码：在 3DS 与 Wii U 上计算得出 5 位密码，在 Switch 上计算得出 8 位密码（Wii 与 DSi 不支持）。

<ChatExample
  :messages="[
    { role: 'user', text: '~mkey 3ds 1 1 12345678' },
    { role: 'bot', key: 'mkey.message.result', params: { result: '64838' } },
  ]"
/>
