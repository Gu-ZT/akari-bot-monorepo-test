---
order: 62
---

# url-audit

此模块用于维护全局 URL 允许规则与阻止规则。模块内的命令均需要超级用户权限。

规则存储在实例的 `data/url_audit/` 目录中。机器人发送消息前会按这些规则检查消息中的 URL。

## 允许列表（allowlist）

### `url-audit allowlist add`

<CommandUsage usage="url-audit allowlist add <url>" :params="['url=要加入允许列表的 URL']" permission="superuser" />

向用户自定义的全局允许列表添加一条精确 URL 规则。若规则已经存在，则返回提示信息。

<ChatExample
  :messages="[
    { role: 'user', text: '~url-audit allowlist add https://zh.minecraft.wiki/w/红石' },
    { role: 'bot', key: 'core.message.url-audit.allowlist.add.success', params: { rule: 'https://zh.minecraft.wiki/w/红石' } },
  ]"
/>

### `url-audit allowlist add-regex`

<CommandUsage usage="url-audit allowlist add-regex <url>" :params="['url=要加入的正则表达式，需完整匹配']" permission="superuser" />

向允许列表添加正则表达式规则。正则表达式必须能够完整匹配目标 URL。若规则无效，机器人会返回具体原因。

<ChatExample
  :messages="[
    { role: 'user', text: '~url-audit allowlist add-regex https://zh.minecraft.wiki/w/.*' },
    { role: 'bot', key: 'core.message.url-audit.allowlist.add.success', params: { rule: 'regex:https://zh.minecraft.wiki/w/.*' } },
  ]"
/>

### `url-audit allowlist remove`

<CommandUsage usage="url-audit allowlist remove <url>" :params="['url=要移除的精确 URL']" permission="superuser" />

从允许列表移除精确 URL 规则。若规则不存在，则返回提示信息。

<ChatExample
  :messages="[
    { role: 'user', text: '~url-audit allowlist remove https://zh.minecraft.wiki/w/红石' },
    { role: 'bot', key: 'core.message.url-audit.allowlist.remove.success', params: { rule: 'https://zh.minecraft.wiki/w/红石' } },
  ]"
/>

### `url-audit allowlist remove-regex`

<CommandUsage usage="url-audit allowlist remove-regex <url>" :params="['url=要移除的正则表达式']" permission="superuser" />

从全局允许列表中移除正则表达式规则。

<ChatExample
  :messages="[
    { role: 'user', text: '~url-audit allowlist remove-regex https://zh.minecraft.wiki/w/.*' },
    { role: 'bot', key: 'core.message.url-audit.allowlist.remove.success', params: { rule: 'regex:https://zh.minecraft.wiki/w/.*' } },
  ]"
/>

### `url-audit allowlist query`

<CommandUsage usage="url-audit allowlist query <url>" :params="['url=要查询的 URL']" permission="superuser" />

查询 URL 匹配的允许规则，逐条列出规则来源与内容。若未匹配到规则，则提示该 URL 未被允许。

<ChatExample
  :messages="[
    { role: 'user', text: '~url-audit allowlist query https://zh.minecraft.wiki/w/红石' },
    {
      role: 'bot',
      key: 'core.message.url-audit.allowlist.query.allowed',
      params: { url: 'https://zh.minecraft.wiki/w/红石', rules: { parts: ['[', { key: 'core.message.url-audit.allowlist.source.user' }, '] regex:https://zh.minecraft.wiki/w/.*'] } },
    },
  ]"
/>

### `url-audit allowlist list`

<CommandUsage usage="url-audit allowlist list" permission="superuser" />

列出全部允许规则，以图片表格展示来源、类型与规则内容。若列表为空，则返回提示信息。

<ChatExample
  :messages="[
    { role: 'user', text: '~url-audit allowlist list' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.url-audit.allowlist.list.title' },
        {
          parts: [
            '（图片表格：',
            { key: 'core.message.url-audit.list.table.header.source' },
            ' / ',
            { key: 'core.message.url-audit.list.table.header.type' },
            ' / ',
            { key: 'core.message.url-audit.list.table.header.rule' },
            '）',
          ],
        },
      ],
    },
  ]"
/>

## 阻止列表（blocklist）

### `url-audit blocklist add`

<CommandUsage usage="url-audit blocklist add <url>" :params="['url=要加入阻止列表的 URL']" permission="superuser" />

向用户自定义的全局阻止列表添加一条精确 URL 规则。若规则已经存在，则返回提示信息。

<ChatExample
  :messages="[
    { role: 'user', text: '~url-audit blocklist add https://promo.ad-network.test/banner' },
    { role: 'bot', key: 'core.message.url-audit.blocklist.add.success', params: { rule: 'https://promo.ad-network.test/banner' } },
  ]"
/>

### `url-audit blocklist add-regex`

<CommandUsage usage="url-audit blocklist add-regex <url>" :params="['url=要加入的正则表达式，需完整匹配']" permission="superuser" />

向阻止列表添加正则表达式规则。正则表达式必须能够完整匹配目标 URL。若规则无效，机器人会返回具体原因。

<ChatExample
  :messages="[
    { role: 'user', text: '~url-audit blocklist add-regex https://promo.ad-network.test/.*' },
    { role: 'bot', key: 'core.message.url-audit.blocklist.add.success', params: { rule: 'regex:https://promo.ad-network.test/.*' } },
  ]"
/>

### `url-audit blocklist remove`

<CommandUsage usage="url-audit blocklist remove <url>" :params="['url=要移除的精确 URL']" permission="superuser" />

从阻止列表移除精确 URL 规则。若规则不存在，则返回提示信息。

<ChatExample
  :messages="[
    { role: 'user', text: '~url-audit blocklist remove https://promo.ad-network.test/banner' },
    { role: 'bot', key: 'core.message.url-audit.blocklist.remove.success', params: { rule: 'https://promo.ad-network.test/banner' } },
  ]"
/>

### `url-audit blocklist remove-regex`

<CommandUsage usage="url-audit blocklist remove-regex <url>" :params="['url=要移除的正则表达式']" permission="superuser" />

从全局阻止列表中移除正则表达式规则。

<ChatExample
  :messages="[
    { role: 'user', text: '~url-audit blocklist remove-regex https://promo.ad-network.test/.*' },
    { role: 'bot', key: 'core.message.url-audit.blocklist.remove.success', params: { rule: 'regex:https://promo.ad-network.test/.*' } },
  ]"
/>

### `url-audit blocklist query`

<CommandUsage usage="url-audit blocklist query <url>" :params="['url=要查询的 URL']" permission="superuser" />

查询 URL 匹配的阻止规则。若未匹配到任何规则，则提示该 URL 未被阻止。

<ChatExample
  :messages="[
    { role: 'user', text: '~url-audit blocklist query https://promo.ad-network.test/banner' },
    {
      role: 'bot',
      key: 'core.message.url-audit.blocklist.query.blocked',
      params: { url: 'https://promo.ad-network.test/banner', rules: { parts: ['[', { key: 'core.message.url-audit.blocklist.source.user' }, '] https://promo.ad-network.test/banner'] } },
    },
  ]"
/>

### `url-audit blocklist list`

<CommandUsage usage="url-audit blocklist list" permission="superuser" />

列出全部阻止规则，以图片表格展示来源、类型与规则内容。若列表为空，则返回提示信息。

<ChatExample
  :messages="[
    { role: 'user', text: '~url-audit blocklist list' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.url-audit.blocklist.list.title' },
        {
          parts: [
            '（图片表格：',
            { key: 'core.message.url-audit.list.table.header.source' },
            ' / ',
            { key: 'core.message.url-audit.list.table.header.type' },
            ' / ',
            { key: 'core.message.url-audit.list.table.header.rule' },
            '）',
          ],
        },
      ],
    },
  ]"
/>
