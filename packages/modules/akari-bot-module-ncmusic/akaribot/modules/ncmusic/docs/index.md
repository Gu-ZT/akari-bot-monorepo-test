# ncmusic

搜索网易云音乐曲目并查看歌曲详情，在支持且已启用音乐卡片的 QQ 平台中可直接发送音乐卡片。

## 命令

### `ncmusic search`

<CommandUsage usage="ncmusic search <keyword> [--legacy]" :params="['keyword=搜索关键词']" permission="public" :options="[{flag: '--legacy', desc: '强制使用文本模式。'}]" />

最多返回前 10 首匹配曲目，超出 10 首时附带折叠提示。

- 输出格式：平台支持图片且未传入 `--legacy` 时渲染为表格图片（含编号、歌曲名称、歌手、专辑名称与 ID）。否则输出文本列表。
- 后续交互：仅有 1 首结果时询问是否查看详情。包含多首时等待你回复编号。编号非数字或越界时返回相应错误提示。
- 选定歌曲后返回详情。QQ 平台且实例启用音乐卡片时直接发送音乐卡片。无匹配曲目时提示未找到结果。

### `ncmusic <sid>`

<CommandUsage usage="ncmusic <sid>" :params="['sid=网易云音乐歌曲 ID']" permission="public" platforms="QQ 群聊 / QQ 私聊" />

按歌曲 ID 获取音乐，仅限 QQ 群聊与 QQ 私聊。实例启用音乐卡片时发送卡片，未启用时返回与 <CommandInline command="ncmusic info" /> 相同的详情。

### `ncmusic info <sid>`

<CommandUsage usage="ncmusic info <sid>" :params="['sid=网易云音乐歌曲 ID']" permission="public" />

返回歌曲封面图片、链接、歌曲名称、歌曲 ID、歌手、专辑名称与专辑 ID。歌曲不存在时提示未找到对应歌曲。
