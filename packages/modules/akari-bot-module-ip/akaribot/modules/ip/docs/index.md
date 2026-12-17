# ip

此模块用于查询 IPv4 或 IPv6 地址的类型、归属地与网络属性，并尝试反向 DNS 解析。返回结果包含国家、地区、城市、经纬度、邮编、组织、自治系统编号（ASN）、UTC 偏移与反向解析主机名。

## 命令

### `ip`

<CommandUsage usage="ip <ip_address>" :params="['ip_address=IPv4 或 IPv6 地址']" permission="public" />

此命令用于查询地址的归属地、网络属性与反向解析主机名。IPv6 地址使用 `::` 压缩写法也可以直接查询。若地址无效，将返回提示信息。

此命令会自动识别并展示常见网络类别（全局、私有、保留、多播、链路本地、回环、未指定与站点本地）以及 IPv6 过渡类型（`ipv4_mapped`、`sixtofour` 与 `teredo`）。

对于 `ipv4_mapped` 与 `sixtofour` 地址，此命令还会额外展示内嵌的 IPv4 地址。地址无法归类时展示为未知。

查询私有、保留、回环、链路本地或未指定地址时，此命令跳过归属地查询与反向解析，仅展示地址类型。在 KOOK、QQ 与 QQBot 平台上，归属地若为 Hong Kong、Macao 或 Taiwan，统一展示为 China。在其他平台上按照查询结果原样展示。

<ChatExample
  :messages="[
    { role: 'user', text: '~ip 8.8.8.8' },
    { role: 'bot', lines: ['8.8.8.8', { parts: [{ key: 'ip.message.type' }, 'IPv4', { key: 'ip.message.ip_property.global' }, { key: 'ip.message.ip_property' }] }, { parts: [{ key: 'ip.message.location' }, 'Mountain View, California, United States (97.822°W, 37.751°N)'] }] },
  ]"
/>
