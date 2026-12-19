# ip

查询 IPv4 与 IPv6 地址的类型、归属地及网络属性，并尝试执行反向 DNS 解析。

## 命令

### `ip`

<CommandUsage usage="ip <ip_address>" :params="['ip_address=IPv4 或 IPv6 地址']" permission="public" />

支持标准 IPv4、IPv6 及使用 `::` 压缩写法的 IPv6 地址，输入无效时返回错误提示。

- **返回字段**：地址类型、城市、地区、国家、经纬度、邮编、组织、自治系统编号（ASN）、时区（UTC 偏移）与反向解析主机名。
- **地址分类**：自动识别全局、私有、保留、多播、链路本地、回环、未指定和站点本地等类别，以及 IPv4 映射、6to4 与 Teredo 等 IPv6 过渡类型（无法归类时显示为未知）。IPv4 映射与 6to4 地址会额外展示内嵌的 IPv4 地址。
- **本地与特殊地址**：查询私有、保留、回环、链路本地或未指定地址时跳过归属地请求与反向解析，仅返回地址类型。
- **平台差异**：在 KOOK、QQ 与 QQBot 平台上，归属地为 Hong Kong、Macao 或 Taiwan 时统一显示为 China。其他平台保留原始返回值。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~ip 8.8.8.8' },
    { role: 'bot', lines: ['8.8.8.8', { parts: [{ key: 'ip.message.type' }, 'IPv4', { key: 'ip.message.ip_property.global' }, { key: 'ip.message.ip_property' }] }, { parts: [{ key: 'ip.message.location' }, 'Mountain View, California, United States (97.822°W, 37.751°N)'] }] },
  ]"
/>
