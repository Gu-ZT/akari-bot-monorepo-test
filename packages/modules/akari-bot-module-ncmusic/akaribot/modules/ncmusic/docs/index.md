# ncmusic

此模块用于搜索网易云音乐歌曲并查询歌曲详情。在支持的平台中，机器人还可以直接发送音乐卡片。

## 命令

### `ncmusic search`

<CommandUsage usage="ncmusic search <keyword> [--legacy]" :params="['keyword=搜索关键词']" permission="public" :options="[{flag: '--legacy', desc: '强制使用文本模式。'}]" />

此命令用于搜索网易云音乐歌曲，最多返回前 10 首匹配结果。

说明：

- 平台支持发送图片且未指定 `--legacy` 时，结果以表格图片展示编号、歌曲名称、歌手、专辑名称与 ID。指定 `--legacy`、平台不支持发送图片或图片生成失败时，结果展示为文本列表。
- 搜索结果仅有 1 首时，机器人会询问你是否查看详情。包含多首结果时，机器人会等待你回复编号。搜索结果超过 10 首时，机器人会附带折叠提示。
- 选定歌曲后，机器人会返回歌曲详情。在 QQ 平台且实例已启用音乐卡片时，机器人会直接发送音乐卡片。
- 未找到匹配歌曲时，机器人会返回未找到结果的提示。
- 你回复非数字内容时，机器人会返回编号无效的提示。编号超出结果范围时，机器人会返回编号超出范围的提示。

### `ncmusic <sid>`

<CommandUsage usage="ncmusic <sid>" :params="['sid=网易云音乐歌曲 ID']" permission="public" platforms="QQ 群聊 / QQ 私聊" />

此命令用于按歌曲 ID 获取音乐，仅在 QQ 群聊与 QQ 私聊中可用。

实例已启用音乐卡片时，机器人会发送音乐卡片。未启用时，机器人会返回与 <CommandInline command="ncmusic info" /> 一致的歌曲详情。

### `ncmusic info <sid>`

<CommandUsage usage="ncmusic info <sid>" :params="['sid=网易云音乐歌曲 ID']" permission="public" />

此命令用于查询歌曲的详细信息，返回结果包含封面图片、歌曲链接、歌曲名称、歌曲 ID、歌手、专辑名称与专辑 ID。歌曲不存在时，机器人会返回未找到对应歌曲的提示。
