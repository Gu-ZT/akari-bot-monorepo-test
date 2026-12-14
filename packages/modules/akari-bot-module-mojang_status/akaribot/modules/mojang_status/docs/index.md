# mojang-status

此模块用于查询 Minecraft 玩家信息、正版验证与 Mojang 服务三项接口的在线状态。

## 命令

### `mojang-status`

<CommandUsage usage="mojang-status" permission="public" :aliases="['mojang_status', 'mcstatus', 'mjs', 'mjsb']" />

此命令按固定顺序输出以下三项服务的在线状态：

- 玩家信息
- 正版验证
- Mojang 服务

三项服务的状态取值为在线或未知。任一接口返回 5xx 状态码或连接失败时，命令返回错误提示，不输出查询结果。

<ChatExample
  :log="[
    '用户：~mojang-status',
    '机器人：玩家信息：在线',
    '正版验证：在线',
    'Mojang 服务：在线',
  ]"
/>
