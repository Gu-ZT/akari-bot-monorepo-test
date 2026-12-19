# ip

此模块用于查询 IPv4 或 IPv6 地址的类型、归属地与网络属性，并尝试反向 DNS 解析。

## 命令

### `ip`

<CommandUsage usage="ip <ip_address>" :params="['ip_address=IPv4 或 IPv6 地址']" permission="public" />

此命令用于查询指定 IP 地址的类型、归属地、网络属性与反向解析主机名。

说明：

- 此命令支持标准 IPv4 与 IPv6 地址，也可以直接查询采用 `::` 压缩写法的 IPv6 地址。
- 返回结果包含地址类型、城市、地区、国家、经纬度、邮编、组织、自治系统编号（ASN）、时区（UTC 偏移）与反向解析主机名。
- 此命令会自动识别全局、私有、保留、多播、链路本地、回环、未指定与站点本地等网络类别，以及 IPv4 映射、6to4 与 Teredo 等 IPv6 过渡类型。地址无法归类时展示为未知。
- 对于 IPv4 映射与 6to4 地址，此命令还会展示内嵌的实际 IPv4 地址。
- 查询私有、保留、回环、链路本地或未指定地址时，此命令跳过归属地查询与反向解析，仅展示地址类型。
- 在 KOOK、QQ 与 QQBot 平台上，若归属地为 Hong Kong、Macao 或 Taiwan，此命令会将其统一展示为 China。在其他平台上按查询结果原样展示。
- 输入无效的 IP 地址时，此命令会返回错误提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~ip 8.8.8.8' },
    { role: 'bot', lines: ['8.8.8.8', { parts: [{ key: 'ip.message.type' }, 'IPv4', { key: 'ip.message.ip_property.global' }, { key: 'ip.message.ip_property' }] }, { parts: [{ key: 'ip.message.location' }, 'Mountain View, California, United States (97.822°W, 37.751°N)'] }] },
  ]"
/>
