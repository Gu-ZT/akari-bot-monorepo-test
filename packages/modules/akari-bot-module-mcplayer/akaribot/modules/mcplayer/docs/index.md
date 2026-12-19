# mcplayer

输入 Minecraft：Java 版玩家名称或 UUID，获取档案信息、NameMC 链接，以及全身渲染图、原始皮肤与披风图片。

## 命令

### `mcplayer`

<CommandUsage usage="mcplayer <username_or_uuid>" :params="['username_or_uuid=玩家名或 UUID']" permission="public" :aliases="['namemc']" />

输入参数按以下规则识别：

- 长度为 32 个字符：视为无连字符 UUID。
- 长度为 36 个字符且含 4 个连字符：移除连字符后按 UUID 查询。
- 其余格式：按玩家名称反查 UUID。

查询成功时返回玩家名称、UUID 与 NameMC 链接，并附带全身渲染图与原始皮肤。该玩家拥有披风时会一并发送披风图片。图片拉取失败时保留文字与链接部分。若玩家不存在或输入无法解析，返回未找到该玩家信息的提示。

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
