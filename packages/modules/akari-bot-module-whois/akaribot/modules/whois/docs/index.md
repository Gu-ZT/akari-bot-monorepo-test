# whois

查询域名的 WHOIS 注册信息，仅输出注册局响应中实际存在的字段。若结果中域名为空或查询失败，返回获取失败的提示。

## 命令

### `whois`

<CommandUsage usage="whois <domain>" :params="['domain=要查询的域名']" permission="public" />

可能返回的字段如下（时间字段统一按会话时区格式化）：

- 域名、WHOIS 服务器：统一转为小写。
- 注册商、DNSSEC、注册人名称、组织、邮编：按原值输出。
- 更新日期、注册日期、截止日期：展示记录更新时间、首次注册时间与到期时间。
- DNS 服务器：去重并转为小写，以英文逗号分隔。
- 邮箱：去重后展示。
- 位置：由地址、城市、州或省、国家字段拼接生成。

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
