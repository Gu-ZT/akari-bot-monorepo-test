# mod-dl

此模块用于按名称同时搜索 CurseForge 与 Modrinth 平台的 Mod。机器人以编号列表形式返回搜索结果，并在你选定 Mod 后按游戏版本提供下载链接与文件名。结果编号按 CurseForge 在前、Modrinth 在后的顺序排列。

## 命令

### `mod-dl`

<CommandUsage usage="mod-dl <mod_name> [<version>]" :params="['mod_name=Mod 名称，作为搜索关键词', 'version=游戏版本号，如 1.20.1']" permission="public" :aliases="['mod_dl', 'moddl']" />

- 此命令按 Mod 名称搜索并提供下载链接。
- `<version>` 符合 `x.y.z`、`x.y` 或 `xwxxa` 这类版本格式时，该参数作为版本过滤条件。
- `<version>` 不符合版本格式时，命令将其并入 Mod 名称一同搜索。
- 省略 `<version>` 时，机器人在你选定 Mod 后会列出候选版本，并等待你再次回复。

交互流程：

1. 机器人从两个站点各获取至多 10 条结果并分组展示。某一站点无结果时展示为“无”。
2. 你回复编号以选择目标 Mod。输入非数字或超出范围时，机器人返回对应的错误提示。
3. 未指定版本时，机器人列出候选版本并等待你再次回复版本号。
4. 机器人返回下载链接与文件名。Modrinth 结果额外附带加载器列表，CurseForge 结果额外附带文件支持的游戏版本。

回复中的版本号未包含在候选列表中时，机器人返回“未找到指定版本”提示。
