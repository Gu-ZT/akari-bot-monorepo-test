---
order: 42
---

# petal

此模块用于管理跨平台积分“花瓣”的查询、每日签到、转账与红包发放，仅在 `enable_petal` 为 `true` 时加载。

## 签到与查询

### `petal`

<CommandUsage :usage="['petal', 'petal [<user>]']" :params="['user=带平台前缀的用户完整 ID']" permission="public" :aliases="['petals']" />

此命令用于查询花瓣数量。省略用户参数时，查询发送者自身的花瓣数量。指定用户时要求具备超级用户权限。

若数据库中尚无该用户的 Union 记录，机器人会先请求确认，确认通过后再创建记录。

<ChatExample
  :messages="[
    { role: 'user', text: '~petal' },
    { role: 'bot', key: 'core.message.petal.self', params: { petal: 42 } },
  ]"
/>

### `petal sign`

<CommandUsage usage="petal sign" permission="public" :aliases="['sign', 'petals sign']" />

此命令用于每日签到，签到后获取花瓣。场景管理员可以通过 <CommandInline command="setup sign false" /> 停用签到功能。签到功能停用时返回停用提示，当日已签到则返回已签到提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~petal sign' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.petal.sign.success' },
        { key: 'petal.message.gained.success', params: { amount: 7 } },
      ],
    },
  ]"
/>

## 转账与管理

### `petal give`

<CommandUsage usage="petal give <petal> <user>" :params="['petal=转账的花瓣数量', 'user=带平台前缀的用户完整 ID']" permission="public" :aliases="['petals give']" />

此命令用于向同一实例内的用户转账花瓣，执行前要求确认。目标用户 ID 必须为包含平台前缀的完整 ID，且前缀与当前会话的 `client_name` 一致。

目标不可为发送者自身，花瓣数量小于或等于 0 时返回错误提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~petal give 5 QQ|519402863' },
    { role: 'bot', key: 'core.message.petal.give.confirm', params: { give_petal: 5, sender: 'QQ|519402863' } },
    { role: 'user', text: '是' },
    { role: 'bot', key: 'core.message.petal.give.success', params: { give_petal: 5, sender: 'QQ|519402863', petal: 42 } },
  ]"
/>

### `petal modify`

<CommandUsage usage="petal modify <petal> [<user>]" :params="['petal=增减的花瓣数量，负数表示扣除', 'user=带平台前缀的用户完整 ID']" permission="superuser" :aliases="['petals modify']" />

此命令用于增减指定用户的花瓣数量，负数表示扣除。省略用户参数时，修改发送者自身的花瓣数量。

若数据库中尚无该用户的 Union 记录，机器人会先请求确认，确认通过后再创建记录。

<ChatExample
  :messages="[
    { role: 'user', text: '~petal modify -10' },
    { role: 'bot', key: 'core.message.petal.modify.self', params: { add_petal: -10, petal: 32 } },
  ]"
/>

### `petal clear`

<CommandUsage usage="petal clear [<user>]" :params="['user=带平台前缀的用户完整 ID']" permission="superuser" :aliases="['petals clear']" />

此命令用于将花瓣清零。省略用户参数时，清空发送者自身的花瓣。

<ChatExample
  :messages="[
    { role: 'user', text: '~petal clear' },
    { role: 'bot', key: 'core.message.petal.clear.self' },
  ]"
/>

## 花瓣红包

### `petal bud send`

<CommandUsage usage="petal bud send <petal> <count> <passcode>" :params="['petal=红包的花瓣总额', 'count=红包份数', 'passcode=领取口令']" permission="public" :aliases="['petals bud send']" />

此命令用于发放花瓣红包（机器人消息中称为“花苞”），执行前要求确认。

- `<petal>` 为总额。
- `<count>` 为份数。
- `<passcode>` 为领取口令。

总额不可小于份数。口令重复时退回已扣除的花瓣。执行成功时返回红包 ID。

<ChatExample
  :messages="[
    { role: 'user', text: '~petal bud send 30 3 布丁' },
    { role: 'bot', key: 'core.message.petal.bud.send.confirm', params: { total: 30, count: 3, code: '布丁' } },
    { role: 'user', text: '是' },
    { role: 'bot', key: 'core.message.petal.bud.send.success', params: { total: 30, count: 3, id: 'K7QX2M9F', cmd: '~petal bud 布丁' } },
  ]"
/>

### `petal bud`

<CommandUsage usage="petal bud <passcode>" :params="['passcode=领取口令']" permission="public" :aliases="['petals bud']" />

此命令用于通过口令领取红包，返回领取结果与获取的花瓣数量。

<ChatExample
  :messages="[
    { role: 'user', text: '~petal bud 布丁' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.petal.bud.receive.success' },
        { key: 'petal.message.gained.success', params: { amount: 10 } },
      ],
    },
  ]"
/>

### `petal bud info`

<CommandUsage usage="petal bud info <id>" :params="['id=红包 ID']" permission="public" :aliases="['petals bud info']" />

此命令用于查看红包的发送者、口令、总额、份数与领取记录。

<ChatExample
  :messages="[
    { role: 'user', text: '~petal bud info K7QX2M9F' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.petal.bud.info', params: { sender: 'QQ|284719305', code: '布丁', total: 30, claimed: 2, count: 3 } },
        { key: 'core.message.petal.bud.info.record', params: { sender: 'QQ|519402863', amount: 12 } },
        { key: 'core.message.petal.bud.info.record', params: { sender: 'QQ|392817460', amount: 10 } },
      ],
    },
  ]"
/>

### `petal bud release`

<CommandUsage usage="petal bud release" permission="superuser" :aliases="['petals bud release']" />

此命令用于强制释放所有过期的花瓣红包（花苞），返回释放数量。无可释放的过期红包时返回提示信息。

<ChatExample
  :messages="[
    { role: 'user', text: '~petal bud release' },
    { role: 'bot', key: 'core.message.petal.bud.release', params: { count: 2 } },
  ]"
/>

## 配置与结算

<ModuleConfig table="config" />

花瓣相关配置项按用途分为 3 组：

- **开关与限额**：`enable_get_petal` 控制是否允许获取花瓣，`petal_gained_limit` 与 `petal_lost_limit` 限制单次增减上限。
- **签到奖励**：`petal_sign_min`、`petal_sign_max` 与 `petal_sign_rate` 控制每日签到的花瓣范围与倍率。
- **周期结算**：定时任务按 `petal_reset_crontab` 结算花瓣（默认值为 `0 0 1 * *`，即每月 1 日，定义于 `config/global/config.global.toml`）。

转账与红包要求目标用户属于同一平台，避免跨平台非正常获取。
