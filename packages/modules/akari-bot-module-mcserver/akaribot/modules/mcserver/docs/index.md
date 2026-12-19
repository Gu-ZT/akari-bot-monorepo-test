# mcserver

此模块可以查询 Minecraft：Java 版与基岩版服务器的简介（MOTD）、在线人数、版本与游戏模式。

## 命令

### `mcserver`

<CommandUsage usage="mcserver <address:port> [-r] [-p]" :params="['address:port=服务器地址，可带端口']" permission="public" :options="[{flag: '-r', desc: '保留原始格式，返回内容不去除 § 颜色代码。'}, {flag: '-p', desc: '在 Java 版结果中附加在线玩家名单，基岩版查询不返回名单。'}]" :aliases="['server']" />

此命令用于查询指定服务器的 MOTD、在线人数、版本与游戏模式。

说明：

- `<address:port>` 为服务器地址，可以包含端口。省略端口时，Java 版默认使用 25565 端口，基岩版默认使用 19132 端口。
- 此命令会并行查询 Java 版与基岩版服务器。任一版本有响应时，机器人会发送对应版本的结果。
- 2 个版本均无响应时，机器人会返回未找到服务器的提示。
- `localhost`、`192.168.*`、`172.16.*` 至 `172.31.*`、`10.*`、`127.*` 与 `0.0.0.*` 会被判定为本机或内网地址。查询这类地址时，机器人会拒绝执行并返回地址无效的提示。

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
