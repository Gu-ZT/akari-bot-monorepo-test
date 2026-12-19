# mod-dl

同步搜索 CurseForge 与 Modrinth 平台的 Mod，按指定的游戏版本返回下载链接与文件名。

## 命令

### `mod-dl`

<CommandUsage usage="mod-dl <mod_name> [<version>]" :params="['mod_name=Mod 名称，作为搜索关键词', 'version=游戏版本号，如 1.20.1']" permission="public" :aliases="['mod_dl', 'moddl']" />

查询流程为多轮会话交互，CurseForge 结果排在 Modrinth 之前，每个站点最多拉取 10 条（无结果时展示为“无”）：

1. 发起搜索并列出带编号的候选 Mod。
2. 你回复编号选择目标 Mod。编号非数字或越界时返回错误提示。
3. 未指定 `<version>` 时，机器人列出候选版本，等待你继续回复版本号。
4. 返回下载链接与文件名，Modrinth 额外附带加载器列表，CurseForge 额外附带支持的游戏版本。

参数解析规则：

- `<version>` 符合 `x.y.z`、`x.y` 或快照格式（例如 `24w14a`）时，按该版本筛选结果。
- 不符合上述格式时，该段文本会并入 Mod 名称一同搜索。

查询会在以下情形终止：

- 2 个站点均无匹配结果时，提示未找到结果。
- 命令行或回复中指定的版本不在候选列表内时，CurseForge 分支与命令行预传版本会提示未找到指定版本，Modrinth 回复分支会直接结束会话。
