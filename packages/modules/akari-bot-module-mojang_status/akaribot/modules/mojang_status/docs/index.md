# mojang-status

此模块用于查询 Minecraft 玩家信息、正版验证与 Mojang 服务 3 项接口的在线状态。

## 命令

### `mojang-status`

<CommandUsage usage="mojang-status" permission="public" :aliases="['mojang_status', 'mcstatus', 'mjs', 'mjsb']" />

此命令按固定顺序输出以下 3 项服务的在线状态：

- 玩家信息
- 正版验证
- Mojang 服务

每项服务的状态展示为在线或未知。若任一接口返回 5xx 状态码或连接失败，此命令会直接返回错误提示并中止本次查询。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~mojang-status' },
    {
      role: 'bot',
      lines: [
        { key: 'mojang_status.message.title' },
        {
          key: 'mojang_status.message.entry',
          params: {
            api: { key: 'mojang_status.service.account' },
            status: { key: 'mojang_status.status.online' },
          },
        },
        {
          key: 'mojang_status.message.entry',
          params: {
            api: { key: 'mojang_status.service.session' },
            status: { key: 'mojang_status.status.online' },
          },
        },
        {
          key: 'mojang_status.message.entry',
          params: {
            api: { key: 'mojang_status.service.services' },
            status: { key: 'mojang_status.status.online' },
          },
        },
      ],
    },
  ]"
/>
