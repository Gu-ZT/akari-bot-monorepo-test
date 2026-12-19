# mcmod

检索 MC 百科（mcmod.cn）的 Mod 与游戏内容条目，返回首条匹配结果的名称、链接与简介。

## 命令

### `mcmod`

<CommandUsage usage="mcmod <mod_name>" :params="['mod_name=Mod 名称或无歧义缩写']" permission="public" />

按 Mod 名称查询词条，`<mod_name>` 支持准确名称或无歧义缩写。无匹配条目或页面获取失败时返回未找到结果的提示。

### `mcmod details`

<CommandUsage usage="mcmod details <content>" :params="['content=物品、方块或实体的 ID 或名称']" permission="public" :aliases="['moddetails']" />

按物品、方块或实体的 ID 或名称查询对应的 MC 百科条目。无匹配条目或页面获取失败时返回未找到结果的提示。
