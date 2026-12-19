---
order: 42
---

# petal

管理跨平台积分“花瓣”的查询、每日签到、转账与红包发放，仅在 `enable_petal` 为 `true` 时加载。

| 命令 | 权限 | 用途 |
| --- | --- | --- |
| `petal` | 公开（查他人需要超级用户） | 查询花瓣数量 |
| `petal sign` | 公开 | 每日签到领取花瓣 |
| `petal give` | 公开 | 向同平台用户转账花瓣 |
| `petal modify` | 超级用户 | 增减指定用户的花瓣数量 |
| `petal clear` | 超级用户 | 清零指定用户的花瓣 |
| `petal bud send` | 公开 | 发放花瓣红包（花苞） |
| `petal bud` | 公开 | 通过口令领取花瓣红包 |
| `petal bud info` | 公开 | 查看红包详情与领取记录 |
| `petal bud release` | 超级用户 | 强制释放全部过期红包 |

## 签到与查询

### `petal`

<CommandUsage :usage="['petal', 'petal [<user>]']" :params="['user=带平台前缀的用户完整 ID']" permission="public" :aliases="['petals']" />

查询花瓣数量。省略参数时查询发送者自身，指定其他用户需要超级用户权限。

数据库中尚无该用户的 Union 记录时，会先请求确认再创建。

<ChatExample
  :messages="[
    { role: 'user', text: '~petal' },
    { role: 'bot', key: 'core.message.petal.self', params: { petal: 42 } },
  ]"
/>

### `petal sign`

<CommandUsage usage="petal sign" permission="public" :aliases="['sign', 'petals sign']" />

每日签到领取花瓣。场景管理员可通过 <CommandInline command="setup sign false" /> 停用。已停用或当日已签到时返回对应提示。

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

向同一实例内的用户转账花瓣，执行前需要确认。目标 ID 必须带平台前缀，且前缀与当前会话的 `client_name` 一致。不可转给自身，数量小于或等于 0 时返回错误提示。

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

增减指定用户的花瓣数量，负数表示扣除。省略用户参数时修改发送者自身。尚无 Union 记录时同样需要先确认再创建。

<ChatExample
  :messages="[
    { role: 'user', text: '~petal modify -10' },
    { role: 'bot', key: 'core.message.petal.modify.self', params: { add_petal: -10, petal: 32 } },
  ]"
/>

### `petal clear`

<CommandUsage usage="petal clear [<user>]" :params="['user=带平台前缀的用户完整 ID']" permission="superuser" :aliases="['petals clear']" />

将花瓣清零，省略用户参数时清空发送者自身。

<ChatExample
  :messages="[
    { role: 'user', text: '~petal clear' },
    { role: 'bot', key: 'core.message.petal.clear.self' },
  ]"
/>

## 花瓣红包

### `petal bud send`

<CommandUsage usage="petal bud send <petal> <count> <passcode>" :params="['petal=红包的花瓣总额', 'count=红包份数', 'passcode=领取口令']" permission="public" :aliases="['petals bud send']" />

发放花瓣红包（机器人消息中称为“花苞”），执行前需要确认。总额 `<petal>` 不可小于份数 `<count>`，口令 `<passcode>` 重复时会退回已扣除的花瓣。成功后返回红包 ID。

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

使用口令领取红包，返回领取结果与获得的花瓣数量。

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

查看红包的发送者、口令、总额、份数与领取记录。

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

强制释放全部过期的花瓣红包（花苞），返回释放数量。无过期红包时返回提示。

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
