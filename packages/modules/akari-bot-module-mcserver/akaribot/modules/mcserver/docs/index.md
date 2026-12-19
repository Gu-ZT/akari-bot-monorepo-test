# mcserver

探测 Minecraft：Java 版与基岩版服务器的在线状态，获取简介（MOTD）、在线人数、版本与游戏模式。

## 命令

### `mcserver`

<CommandUsage usage="mcserver <address:port> [-r] [-p]" :params="['address:port=服务器地址，可带端口']" permission="public" :options="[{flag: '-r', desc: '保留原始格式，返回内容不去除 § 颜色代码。'}, {flag: '-p', desc: '在 Java 版结果中附加在线玩家名单，基岩版查询不返回名单。'}]" :aliases="['server']" />

并行查询 Java 版与基岩版协议，任一版本有响应时返回对应结果，2 个版本均无响应时提示未找到服务器。

- 省略端口时，Java 版默认探测 25565 端口，基岩版默认探测 19132 端口。
- `localhost`、`192.168.*`、`172.16.*` 至 `172.31.*`、`10.*`、`127.*` 与 `0.0.0.*` 会被拦截为本机或内网地址，机器人会拒绝查询并提示地址无效。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~mcserver mc.hypixel.net' },
    {
      role: 'bot',
      lines: [
        '[JE]',
        'Hypixel Network [1.8/26.3]',
        { parts: [{ key: 'server.message.player' }, '19399 / 200000'] },
      ],
    },
  ]"
/>
