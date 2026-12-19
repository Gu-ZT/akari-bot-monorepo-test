# idlist

按关键词检索 Minecraft：基岩版 ID 映射表，列出匹配的标识符与对应值。

## 命令

### `idlist`

<CommandUsage usage="idlist <query>" :params="['query=检索关键词']" permission="public" />

执行关键词检索。

- 每条输出格式为“枚举名称：键 -> 值”，多行值仅保留首行。
- 单次最多显示 5 条。结果更多时会在末尾附带折叠提示与完整结果页链接。
- 无匹配条目时返回未找到提示。

示例：

<ChatExample
  :log="[
    '用户：~idlist chiseled_polished_blackstone',
    '机器人：方块：chiseled_polished_blackstone -> 雕纹磨制黑石',
    '物品：chiseled_polished_blackstone -> 雕纹磨制黑石',
    '配方：minecraft:chiseled_polished_blackstone -> <工作台>磨制黑石台阶*2->雕纹磨制黑石',
  ]"
/>
