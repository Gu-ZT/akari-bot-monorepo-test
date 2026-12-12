# mcplayer

此模块可以按玩家名称或 UUID 查询 Minecraft：Java 版玩家信息，返回名称、UUID、NameMC 链接，以及皮肤、渲染图与披风图片。

## 命令

### `mcplayer`

<CommandUsage usage="mcplayer <username_or_uuid>" :params="['username_or_uuid=玩家名或 UUID']" permission="public" :aliases="['namemc']" />

此命令用于按玩家名称或 UUID 查询玩家信息。参数按以下规则解析：

- 参数长度为 32 时，按无连字符 UUID 处理。
- 参数长度为 36 并且包含 4 个连字符时，按带连字符 UUID 处理，查询前移除连字符。
- 其余输入按玩家名称解析为 UUID。

玩家不存在或名称无法解析时，命令返回未找到提示。

结果附带渲染图与皮肤。渲染图为全身像，皮肤为原始皮肤文件。存在披风时会一并附带披风图片。

图片获取失败时，命令仅返回名称、UUID 与 NameMC 链接。

示例：

<ChatExample
  :log="[
    '用户：~mcplayer Notch',
    '机器人：Notch (069a79f444e94726a5befca90e38aaf5)',
    'https://namemc.com/profile/Notch',
    '![渲染图](mcplayer-render.png){natural}',
    '![皮肤](mcplayer-skin.png){natural}',
  ]"
/>
