# idlist

此模块用于查询 Minecraft：基岩版的 ID 映射表，按关键词检索标识符及其对应值。

## 命令

### `idlist`

<CommandUsage usage="idlist <query>" :params="['query=检索关键词']" permission="public" />

此命令用于按关键词查询 ID 映射表。

说明：

- 每条结果显示为“枚举名称：键 -> 值”。若值包含多行内容，则仅展示首行。
- 单次查询最多展示 5 条结果。匹配结果超过 5 条时，此命令在末尾附带折叠提示与完整结果页面链接。
- 未检索到匹配条目时，此命令返回未找到匹配结果的提示。

示例：

<ChatExample
  :log="[
    '用户：~idlist chiseled_polished_blackstone',
    '机器人：方块：chiseled_polished_blackstone -> 雕纹磨制黑石',
    '物品：chiseled_polished_blackstone -> 雕纹磨制黑石',
    '配方：minecraft:chiseled_polished_blackstone -> <工作台>磨制黑石台阶*2->雕纹磨制黑石',
  ]"
/>
