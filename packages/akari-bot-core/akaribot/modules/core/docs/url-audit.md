---
order: 62
---

# url-audit

此模块用于维护全局 URL 允许规则与阻止规则。模块内的命令均需要超级用户权限。规则存储在实例的 `data/url_audit/` 目录中。机器人发送消息前会按这些规则检查消息中的 URL。

## 允许列表（allowlist）

### `url-audit allowlist add`

<CommandUsage usage="url-audit allowlist add <url>" :params="['url=要加入允许列表的 URL']" permission="superuser" />

向用户自定义的全局允许列表添加一条精确 URL 规则。若规则已经存在，则返回提示信息。

<ChatExample
  :log="[
    '用户：~url-audit allowlist add https://example.com/news/1',
    '机器人：已将规则加入用户自定义 URL 允许列表：https://example.com/news/1',
  ]"
/>

### `url-audit allowlist add-regex`

<CommandUsage usage="url-audit allowlist add-regex <url>" :params="['url=要加入的正则表达式，需完整匹配']" permission="superuser" />

向允许列表添加正则表达式规则。正则表达式必须能够完整匹配目标 URL。若规则无效，机器人会返回具体原因。

<ChatExample
  :log="[
    '用户：~url-audit allowlist add-regex https://example.com/(news|blog)/.*',
    '机器人：已将规则加入用户自定义 URL 允许列表：regex:https://example.com/(news|blog)/.*',
  ]"
/>

### `url-audit allowlist remove`

<CommandUsage usage="url-audit allowlist remove <url>" :params="['url=要移除的精确 URL']" permission="superuser" />

从允许列表移除精确 URL 规则。若规则不存在，则返回提示信息。

<ChatExample
  :log="[
    '用户：~url-audit allowlist remove https://example.com/news/1',
    '机器人：已从用户自定义 URL 允许列表删除规则：https://example.com/news/1',
  ]"
/>

### `url-audit allowlist remove-regex`

<CommandUsage usage="url-audit allowlist remove-regex <url>" :params="['url=要移除的正则表达式']" permission="superuser" />

从全局允许列表中移除正则表达式规则。

<ChatExample
  :log="[
    '用户：~url-audit allowlist remove-regex https://example.com/(news|blog)/.*',
    '机器人：已从用户自定义 URL 允许列表删除规则：regex:https://example.com/(news|blog)/.*',
  ]"
/>

### `url-audit allowlist query`

<CommandUsage usage="url-audit allowlist query <url>" :params="['url=要查询的 URL']" permission="superuser" />

查询 URL 匹配的允许规则，逐条列出规则来源与内容。若未匹配到规则，则提示该 URL 未被允许。

<ChatExample
  :log="[
    '用户：~url-audit allowlist query https://example.com/news/1',
    '机器人：https://example.com/news/1 已被以下全局规则放行：',
    '[用户规则] regex:https://example.com/(news|blog)/.*',
  ]"
/>

### `url-audit allowlist list`

<CommandUsage usage="url-audit allowlist list" permission="superuser" />

列出全部允许规则，以图片表格展示来源、类型与规则内容。若列表为空，则返回提示信息。

<ChatExample
  :log="[
    '用户：~url-audit allowlist list',
    '机器人：全局 URL 允许列表规则：',
    '（图片表格：来源 / 类型 / 规则）',
  ]"
/>

## 阻止列表（blocklist）

### `url-audit blocklist add`

<CommandUsage usage="url-audit blocklist add <url>" :params="['url=要加入阻止列表的 URL']" permission="superuser" />

向用户自定义的全局阻止列表添加一条精确 URL 规则。若规则已经存在，则返回提示信息。

<ChatExample
  :log="[
    '用户：~url-audit blocklist add https://example.com/ads/1',
    '机器人：已将规则加入用户自定义 URL 阻止列表：https://example.com/ads/1',
  ]"
/>

### `url-audit blocklist add-regex`

<CommandUsage usage="url-audit blocklist add-regex <url>" :params="['url=要加入的正则表达式，需完整匹配']" permission="superuser" />

向阻止列表添加正则表达式规则。正则表达式必须能够完整匹配目标 URL。若规则无效，机器人会返回具体原因。

<ChatExample
  :log="[
    '用户：~url-audit blocklist add-regex https://example.com/ads/.*',
    '机器人：已将规则加入用户自定义 URL 阻止列表：regex:https://example.com/ads/.*',
  ]"
/>

### `url-audit blocklist remove`

<CommandUsage usage="url-audit blocklist remove <url>" :params="['url=要移除的精确 URL']" permission="superuser" />

从阻止列表移除精确 URL 规则。若规则不存在，则返回提示信息。

<ChatExample
  :log="[
    '用户：~url-audit blocklist remove https://example.com/ads/1',
    '机器人：已从用户自定义 URL 阻止列表删除规则：https://example.com/ads/1',
  ]"
/>

### `url-audit blocklist remove-regex`

<CommandUsage usage="url-audit blocklist remove-regex <url>" :params="['url=要移除的正则表达式']" permission="superuser" />

从全局阻止列表中移除正则表达式规则。

<ChatExample
  :log="[
    '用户：~url-audit blocklist remove-regex https://example.com/ads/.*',
    '机器人：已从用户自定义 URL 阻止列表删除规则：regex:https://example.com/ads/.*',
  ]"
/>

### `url-audit blocklist query`

<CommandUsage usage="url-audit blocklist query <url>" :params="['url=要查询的 URL']" permission="superuser" />

查询 URL 匹配的阻止规则。若未匹配到任何规则，则提示该 URL 未被阻止。

<ChatExample
  :log="[
    '用户：~url-audit blocklist query https://example.com/ads/1',
    '机器人：https://example.com/ads/1 已被以下全局规则拦截：',
    '[用户规则] https://example.com/ads/1',
  ]"
/>

### `url-audit blocklist list`

<CommandUsage usage="url-audit blocklist list" permission="superuser" />

列出全部阻止规则，以图片表格展示来源、类型与规则内容。若列表为空，则返回提示信息。

<ChatExample
  :log="[
    '用户：~url-audit blocklist list',
    '机器人：全局 URL 阻止列表规则：',
    '（图片表格：来源 / 类型 / 规则）',
  ]"
/>
