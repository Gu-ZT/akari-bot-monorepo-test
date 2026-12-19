# mcmod

此模块用于查询 MC 百科（mcmod.cn）的 Mod 条目，返回首条搜索结果的名称、链接与简介。

## 命令

### `mcmod`

<CommandUsage usage="mcmod <mod_name>" :params="['mod_name=Mod 名称或无歧义缩写']" permission="public" />

此命令用于按 Mod 名称查询 MC 百科条目。

说明：

- 你可以在 `<mod_name>` 中传入 Mod 的无歧义缩写或准确名称。
- 此命令仅返回首条搜索结果的名称、链接与简介。
- 若无匹配条目或页面获取失败，此命令会返回未找到结果的提示。

### `mcmod details`

<CommandUsage usage="mcmod details <content>" :params="['content=物品、方块或实体的 ID 或名称']" permission="public" :aliases="['moddetails']" />

此命令用于按 Mod 内容查询 MC 百科条目。

说明：

- 你可以在 `<content>` 中传入物品、方块或实体的 ID 或准确名称。
- 此命令仅返回首条搜索结果的名称、链接与简介。
- 若无匹配条目或页面获取失败，此命令会返回未找到结果的提示。
