# whois

此模块用于查询域名的 WHOIS 注册信息。机器人按照响应中实际存在的字段，逐项展示域名、注册商、日期、DNS 服务器、邮箱、注册人与位置信息。

## 命令

### `whois`

<CommandUsage usage="whois <domain>" :params="['domain=要查询的域名']" permission="public" />

此命令用于查询域名的 WHOIS 注册信息，仅输出响应中存在的字段。若结果中域名为空或查询失败，此命令会返回获取失败的提示。

返回字段：

- 域名：查询结果中的域名，统一转换为小写。
- 注册商：域名注册商。
- WHOIS 服务器：响应查询的 WHOIS 服务器，统一转换为小写。
- 更新日期：记录最后更新时间，按会话时区格式化。
- 注册日期：域名首次注册时间，按会话时区格式化。
- 截止日期：域名到期时间，按会话时区格式化。
- DNS 服务器：名称服务器列表，去除重复项并转换为小写，以英文逗号分隔。
- 邮箱：注册人邮箱，去除重复项后展示。
- DNSSEC：域名系统安全扩展状态。
- 名称：注册人名称。
- 组织：注册人组织。
- 位置：通过地址、城市、州或省、国家字段拼接生成。
- 邮编：注册人邮政编码。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~whois minecraft.wiki' },
    {
      role: 'bot',
      lines: [
        { parts: [{ key: 'whois.message.domain_name' }, 'minecraft.wiki'] },
        { parts: [{ key: 'whois.message.registrar' }, 'Cloudflare, Inc.'] },
        { parts: [{ key: 'whois.message.whois_server' }, 'whois.nic.wiki'] },
      ],
    },
  ]"
/>
