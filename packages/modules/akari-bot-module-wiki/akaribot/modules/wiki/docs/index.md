---
hero:
  image: /module-wiki/assets/mediawiki.svg
  alt: MediaWiki 标志
  tagline: 查询 MediaWiki 页面、模板与最近更改。
  fit: contain
  background: "#f8f9fa"
---

# wiki

面向 MediaWiki 站点的综合工具集，涵盖条目与模板查询、InterWiki 跨站查询、请求标头与标题前缀定制，以及允许/阻止列表审核、机器人账号管理、日志监控与周报订阅。

`wiki`、`ab`、`rc`、`newbie` 与 `user` 默认请求当前会话绑定的 Wiki，`wiki-audit` 与 `wiki-bot` 直接在命令参数中指定目标地址。

- 管理员先执行 <CommandInline command="wiki set <站点地址>" /> 绑定默认站点，再按需通过 <CommandInline command="wiki iw add <前缀> <站点地址>" /> 配置跨站前缀。
- 绑定后即可用 <CommandInline command="wiki <标题>" /> 查条目，启用 `wiki-inline` 后也可在消息内直接写 `[[标题]]`。
- 站点维护可使用 <CommandInline command="ab" />、<CommandInline command="rc" /> 查看日志，超级用户可通过 <CommandInline command="wikilog" /> 开启自动监控。

## wiki

### `wiki`

<CommandUsage :usage="['wiki', 'wiki <pagename> [-l <lang>]']" :params="['pagename=页面标题，可带 InterWiki 前缀', 'lang=语言代码，如 zh、en']" permission="public" :options="[{flag: '-l', desc: '查找该页面的对应语言版本，无结果时返回当前语言。'}]" />

省略标题时返回默认 Wiki 主页，尚未绑定默认站点时提示先执行配置。

- 填写标题后查询对应页面，参数含模板或解析函数表达式时先对魔术字与解析函数求值，再查询其中的普通模板页面。
- 若会话设置了自定义前缀，会自动拼接到标题前。标题带已配置的 InterWiki 前缀时路由至对应站点。
- 平台支持按钮时默认采用 `button` 模式，回复摘要与链接并附带“渲染预览图”（发送截图）与“╳”（删除回复及已发截图）2 个按钮。
- 平台不支持按钮时自动使用 `auto` 模式。切换为 <CommandInline command="wiki style card" /> 后展示为无按钮的图文卡片。

示例：

<ChatExample
  caption="默认 button 模式。点击“渲染预览图”查看截图，点击“╳”删除回复与截图。"
  :log="[
    '用户：~wiki 泥土',
    '机器人：泥土（Dirt）是一种在主世界中大量生成的软质方块。',
    '`https://zh.minecraft.wiki/w/泥土`',
  ]"
  :buttons="[
    {
      label: { key: 'wiki.message.render.action.button' },
      loading: '正在生成预览图',
      reply: ['机器人：![泥土页面预览](wiki-preview-dirt.jpg){natural}'],
    },
    { label: { key: 'wiki.message.render.action.delete' }, dismiss: true },
  ]"
/>

<ChatExample
  caption="省略标题时查询默认 Wiki 的主页。"
  :log="[
    '用户：~wiki',
    '机器人：欢迎来到这个完全公开、可自由编辑的Wiki，中文Minecraft Wiki。这里致力于收集一切和Minecraft系列有关的信息。任何人都可以为Wiki作出贡献！',
    '`https://zh.minecraft.wiki/`',
  ]"
/>

<ChatExample
  caption="尚未设置默认 Wiki 时，查询会提示先设置，并附带推荐 Wiki 按钮。"
  :messages="[
    { role: 'user', text: '~wiki 泥土' },
    {
      role: 'bot',
      lines: [
        { key: 'wiki.message.set.not_set', params: { cmd: '~wiki set' } },
        { key: 'wiki.message.set.not_set.recommend' },
      ],
    },
  ]"
  :buttons="[
    {
      label: 'Minecraft Wiki',
      reply: { key: 'wiki.message.set.success', params: { name: 'Minecraft Wiki (zh)' } },
    },
  ]"
/>

### `wiki magic`

<CommandUsage usage="wiki magic <expression> [-p <page>]" :params="['expression=魔术字表达式，可省略花括号', 'page=求值用的页面上下文']" permission="public" :options="[{flag: '-p', desc: '指定魔术字求值时的页面上下文，含空格的标题用引号包裹。'}]" />

对目标 Wiki 注册的魔术字与扩展解析函数求值（支持 `#expr`、字符串处理与站点变量），返回短文本或查询链接。表达式不完整、魔术字不受支持、缺少页面上下文或结果过长时返回对应提示。

示例：

<ChatExample
  :log="[
    '用户：~wiki magic #expr:6*7',
    '机器人：42',
  ]"
/>

### `wiki id`

<CommandUsage usage="wiki id <pageid> [-l <lang>]" :params="['pageid=数字页面 ID，可带 InterWiki 前缀', 'lang=语言代码，如 zh、en']" permission="public" :options="[{flag: '-l', desc: '查找该页面的对应语言版本，无结果时返回当前语言。'}]" />

按数字页面 ID 查询条目，可带 InterWiki 前缀。移除前缀后必须为纯数字，否则返回错误提示。

示例：

<ChatExample
  :log="[
    '用户：~wiki id 6054',
    '机器人：苦力怕（Creeper）是常见的敌对生物，它会悄无声息地接近玩家，当距离目标3格以内时就会开始爆炸。',
    '`https://zh.minecraft.wiki/w/苦力怕`',
  ]"
/>

### `wiki random`

<CommandUsage usage="wiki random" permission="public" />

从默认 Wiki 的条目命名空间随机抽取一个页面返回。

示例：

<ChatExample
  :log="[
    '用户：~wiki random',
    '机器人：末影人（Enderman）是一种来自末地、会瞬移的高大黑色敌对生物。',
    '`https://zh.minecraft.wiki/w/末影人`',
  ]"
/>

### `wiki search`

<CommandUsage usage="wiki search <pagename>" :params="['pagename=搜索关键词']" permission="public" />

搜索页面并返回最多 5 条候选结果，回复编号或点击按钮即可打开对应条目。

示例：

<ChatExample
  caption="点击编号查询页面。页面回复同样附带预览与删除按钮。"
  :messages="[
    { role: 'user', text: '~wiki search 苔藓块' },
    {
      role: 'bot',
      lines: [
        { key: 'wiki.message.search' },
        { key: 'wiki.message.search.prompt.button' },
      ],
    },
  ]"
  :buttons="[
    {
      label: '1. 苔藓块',
      loading: '正在打开页面',
      reply: [
        '机器人：苔藓块（Moss Block）是一种生成于繁茂洞穴、能在骨粉的作用下快速蔓延的植物方块。',
        '`https://zh.minecraft.wiki/w/苔藓块`',
      ],
      buttons: [
        {
          label: { key: 'wiki.message.render.action.button' },
          loading: '正在生成预览图',
          reply: ['机器人：![苔藓块页面预览](wiki-preview-moss.jpg){natural}'],
        },
        { label: { key: 'wiki.message.render.action.delete' }, dismiss: true },
      ],
    },
    {
      label: '2. 苍白苔藓块',
      loading: '正在打开页面',
      reply: [
        '机器人：苍白苔藓块（Pale Moss Block）是一种生成于苍白之园生物群系的方块。',
        '`https://zh.minecraft.wiki/w/苍白苔藓块`',
      ],
      buttons: [
        {
          label: { key: 'wiki.message.render.action.button' },
          loading: '正在生成预览图',
          reply: ['机器人：![苍白苔藓块页面预览](wiki-preview-pale-moss.jpg){natural}'],
        },
        { label: { key: 'wiki.message.render.action.delete' }, dismiss: true },
      ],
    },
  ]"
/>

### `wiki render`

<CommandUsage usage="wiki render (button|auto|off)" :params="['button|auto|off=渲染方式']" permission="admin" />

设置页面截图的触发方式：

- `button`：回复中附带预览按钮。
- `auto`：自动补发页面截图。
- `off`：关闭页面渲染。

示例：

<ChatExample
  caption="button 模式：页面回复仅显示摘要、链接与预览按钮。"
  :messages="[
    { role: 'user', text: '~wiki render button' },
    { role: 'bot', key: 'wiki.message.render.button' },
    { role: 'user', text: '~wiki 泥土' },
    {
      role: 'bot',
      lines: [
        '泥土（Dirt）是一种在主世界中大量生成的软质方块。',
        '`https://zh.minecraft.wiki/w/泥土`',
      ],
    },
  ]"
  :buttons="[
    {
      label: { key: 'wiki.message.render.action.button' },
      loading: '正在生成预览图',
      reply: ['机器人：![泥土页面预览](wiki-preview-dirt.jpg){natural}'],
    },
    { label: { key: 'wiki.message.render.action.delete' }, dismiss: true },
  ]"
/>

<ChatExample
  caption="auto 模式：发送摘要与链接后自动补发页面截图，不显示预览按钮。"
  :messages="[
    { role: 'user', text: '~wiki render auto' },
    { role: 'bot', key: 'wiki.message.render.auto' },
    { role: 'user', text: '~wiki 泥土' },
    {
      role: 'bot',
      lines: [
        '泥土（Dirt）是一种在主世界中大量生成的软质方块。',
        '`https://zh.minecraft.wiki/w/泥土`',
        '![泥土页面预览](wiki-preview-dirt.jpg){natural}',
      ],
    },
  ]"
/>

<ChatExample
  caption="off 模式：仅发送摘要与链接，不渲染页面截图。"
  :messages="[
    { role: 'user', text: '~wiki render off' },
    { role: 'bot', key: 'wiki.message.render.off' },
    { role: 'user', text: '~wiki 泥土' },
    {
      role: 'bot',
      lines: [
        '泥土（Dirt）是一种在主世界中大量生成的软质方块。',
        '`https://zh.minecraft.wiki/w/泥土`',
      ],
    },
  ]"
/>

### `wiki style`

<CommandUsage usage="wiki style (text|card)" :params="['text|card=消息样式']" permission="admin" platforms="QQ（官方）机器人" />

切换消息展示样式（默认 `text`）。`card` 模式将页面回复渲染为图文卡片，取页面标题、页面描述与代表图的 100 像素缩略图。页面无代表图，或目标包含修订号/差异对比时展示无图卡片。由于卡片不支持按钮，`button` 预览模式会自动转为 `auto`。

示例：

<ChatExample
  caption="切换后页面查询改用卡片消息。卡片消息不支持按钮，button 预览模式改用 auto。"
  :messages="[
    { role: 'user', text: '~wiki style card' },
    { role: 'bot', key: 'wiki.message.style.card' },
  ]"
/>

<ChatExample
  caption="卡片样式：查询“石头”时返回的图文卡片。"
  :log="['用户：~wiki 石头']"
  :card="{
    title: '石头',
    description: '石头（Stone）是在主世界中大量存在的方块。',
    url: 'https://zh.minecraft.wiki/w/石头',
    image: 'wiki-card-stone.png',
    domain: 'zh.minecraft.wiki',
  }"
/>

### `wiki set`

<CommandUsage usage="wiki set <wikiurl>" :params="['wikiurl=页面、站点或 API 地址']" permission="admin" :aliases="['wiki_start_site']" />

绑定当前会话的默认 Wiki（支持传入页面、站点或 API 地址），每个会话仅保留 1 个，重复设置会覆盖原值。地址无法解析时返回失败详情，命中全局阻止列表时拒绝设置。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki set https://zh.minecraft.wiki' },
    { role: 'bot', key: 'wiki.message.set.success', params: { name: 'Minecraft Wiki (zh)' } },
  ]"
/>

### `wiki iw add`

<CommandUsage usage="wiki iw add <interwiki> <wikiurl>" :params="['interwiki=InterWiki 前缀名', 'wikiurl=站点地址，解析为 API 地址']" permission="admin" :aliases="['wiki iw set']" />

添加或覆盖自定义 InterWiki 前缀，`<wikiurl>` 会先解析为 API 地址再保存，解析失败时返回详情。本组子命令的 `wiki iw` 前缀均可简写为 `interwiki`（例如 <CommandInline command="interwiki list" />）。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki iw add wikipedia https://zh.wikipedia.org' },
    {
      role: 'bot',
      key: 'wiki.message.iw.add.success',
      params: { iw: 'wikipedia', name: '维基百科 (zh)' },
    },
  ]"
/>

### `wiki iw remove`

<CommandUsage usage="wiki iw remove <interwiki>" :params="['interwiki=InterWiki 前缀名']" permission="admin" :aliases="['wiki iw del', 'wiki iw delete']" />

删除指定的自定义 InterWiki 前缀，前缀未设置时也返回成功。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki iw remove wikipedia' },
    { role: 'bot', key: 'wiki.message.iw.remove.success', params: { iw: 'wikipedia' } },
  ]"
/>

### `wiki iw list`

<CommandUsage usage="wiki iw list [--legacy]" permission="public" :options="[{flag: '--legacy', desc: '强制使用文本列表。'}]" />

列出当前会话的自定义 InterWiki，并附带查看默认 Wiki 内置表的链接。支持图片时渲染为表格图片，传入 `--legacy` 时输出纯文本。未配置任何前缀时提示添加方法。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki iw list --legacy' },
    {
      role: 'bot',
      lines: [
        { key: 'wiki.message.iw.list.legacy' },
        'wikipedia: https://zh.wikipedia.org/w/api.php',
        {
          key: 'wiki.message.iw.list.prompt',
          params: { url: '`https://zh.minecraft.wiki/w/Special:Interwiki`' },
        },
      ],
    },
  ]"
/>

### `wiki iw get`

<CommandUsage usage="wiki iw get <interwiki>" :params="['interwiki=InterWiki 前缀名']" permission="public" />

查看指定 InterWiki 前缀映射的 API 地址，未配置时提示未找到该前缀。

示例：

<ChatExample
  :log="[
    '用户：~wiki iw get wikipedia',
    '机器人：`https://zh.wikipedia.org/w/api.php`',
  ]"
/>

### `wiki headers show`

<CommandUsage usage="wiki headers show" permission="public" />

以 JSON 对象输出当前会话的自定义请求标头，未设置时返回 `{}`。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki headers show' },
    {
      role: 'bot',
      key: 'wiki.message.headers.show',
      params: { headers: '{}', cmd: '~wiki headers add', prefix: '~' },
    },
  ]"
/>

### `wiki headers add`

<CommandUsage usage="wiki headers add <headers>" :params="['headers=JSON 对象，标头名与内容']" permission="admin" />

添加或覆盖请求标头，传入由标头名称与内容组成的 JSON 对象，格式无效时返回失败提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki headers add {&quot;accept-language&quot;:&quot;zh-CN&quot;}' },
    {
      role: 'bot',
      key: 'wiki.message.headers.add.success',
      params: { headers: '{&quot;accept-language&quot;:&quot;zh-CN&quot;}' },
    },
  ]"
/>

### `wiki headers remove`

<CommandUsage usage="wiki headers remove <headerkey>" :params="['headerkey=要删除的标头名']" permission="admin" />

按名称移除指定请求标头，不存在时返回失败提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki headers remove accept-language' },
    { role: 'bot', key: 'wiki.message.headers.add.success', params: { headers: '{}' } },
  ]"
/>

### `wiki headers reset`

<CommandUsage usage="wiki headers reset" permission="admin" />

清空当前会话的全部自定义请求标头。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki headers reset' },
    { role: 'bot', key: 'wiki.message.headers.reset.success' },
  ]"
/>

### `wiki prefix set`

<CommandUsage usage="wiki prefix set <prefix>" :params="['prefix=拼在查询标题前的文本']" permission="admin" />

设置查询标题的默认前缀，用于统一命名空间或区分同名页面。设置后查询时会自动拼接在标题之前。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki prefix set Help:' },
    { role: 'bot', key: 'wiki.message.prefix.set.success', params: { wiki_prefix: 'Help:' } },
  ]"
/>

### `wiki prefix reset`

<CommandUsage usage="wiki prefix reset" permission="admin" />

清除自定义标题前缀，恢复按原始标题查询。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki prefix reset' },
    { role: 'bot', key: 'wiki.message.prefix.reset.success' },
  ]"
/>

### `wiki redlink`

<CommandUsage usage="wiki redlink (true|false)" :params="['true|false=启用或停用编辑链接']" permission="admin" />

控制查询的页面不存在时是否附带编辑链接。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki redlink true' },
    { role: 'bot', key: 'wiki.message.redlink.enable' },
  ]"
/>

## wiki-inline

<ModuleAlias names="wiki_inline, wiki_regex" />

无需命令前缀，机器人自动匹配消息中的以下语法：

- `[[标题]]`：查询页面，忽略以 `#` 开头的标题。去除重复标题后，最多处理 5 个页面。
- 使用双层花括号包裹的模板名称或表达式：解析模板调用、魔术字与解析函数。
- `≺标题≻` 或 `⧼标题⧽`：查询 MediaWiki 命名空间页面。
- Wiki 页面 URL：生成 Infobox 预览或返回文件，具体形式取决于页面渲染配置。

## wiki-audit

### `wiki-audit trust`

<CommandUsage usage="wiki-audit trust <wikiurl>" :params="['wikiurl=页面、站点或 API 地址']" permission="superuser" :aliases="['wiki_audit trust', 'wau trust']" />

从 Wiki 页面、站点或 API 地址解析出 API 地址并加入全局 URL 允许列表。解析失败或已位于阻止列表时返回失败提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki-audit trust https://zh.minecraft.wiki' },
    {
      role: 'bot',
      key: 'core.message.url-audit.allowlist.add.success',
      params: { rule: 'https://zh.minecraft.wiki/api.php' },
    },
  ]"
/>

### `wiki-audit block`

<CommandUsage usage="wiki-audit block <wikiurl>" :params="['wikiurl=页面、站点或 API 地址']" permission="superuser" :aliases="['wiki_audit block', 'wau block']" />

解析出 API 地址并加入全局 URL 阻止列表。无法解析时返回失败提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki-audit block https://zh.wikipedia.org' },
    {
      role: 'bot',
      key: 'core.message.url-audit.blocklist.add.success',
      params: { rule: 'https://zh.wikipedia.org/w/api.php' },
    },
  ]"
/>

### `wiki-audit distrust`

<CommandUsage usage="wiki-audit distrust <wikiurl>" :params="['wikiurl=页面、站点或 API 地址']" permission="superuser" :aliases="['wiki_audit distrust', 'wau distrust']" />

从全局 URL 用户允许列表中移除对应 API 地址，未收录时提示未找到。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki-audit distrust https://zh.minecraft.wiki' },
    {
      role: 'bot',
      key: 'core.message.url-audit.allowlist.remove.success',
      params: { rule: 'https://zh.minecraft.wiki/api.php' },
    },
  ]"
/>

### `wiki-audit unblock`

<CommandUsage usage="wiki-audit unblock <wikiurl>" :params="['wikiurl=页面、站点或 API 地址']" permission="superuser" :aliases="['wiki_audit unblock', 'wau unblock']" />

从全局 URL 用户阻止列表中移除对应 API 地址，未收录时提示未找到。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki-audit unblock https://zh.wikipedia.org' },
    {
      role: 'bot',
      key: 'core.message.url-audit.blocklist.remove.success',
      params: { rule: 'https://zh.wikipedia.org/w/api.php' },
    },
  ]"
/>

### `wiki-audit query`

<CommandUsage usage="wiki-audit query <wikiurl>" :params="['wikiurl=页面、站点或 API 地址']" permission="superuser" :aliases="['wiki_audit query', 'wau query']" />

解析 API 地址并核对匹配的全局允许列表规则及其来源，无匹配规则时返回未授权提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki-audit query https://zh.minecraft.wiki' },
    {
      role: 'bot',
      key: 'core.message.url-audit.allowlist.query.allowed',
      params: {
        url: 'https://zh.minecraft.wiki/api.php',
        rules: {
          parts: [
            '[',
            { key: 'core.message.url-audit.allowlist.source.user' },
            '] https://zh.minecraft.wiki/api.php',
          ],
        },
      },
    },
  ]"
/>

## wiki-bot

### `wiki-bot login`

<CommandUsage usage="wiki-bot login <apilink> <account> <password>" :params="['apilink=页面、站点或 API 地址', 'account=机器人账号用户名', 'password=账号密码']" permission="superuser" :aliases="['wiki_bot login', 'wbot login']" />

登录并保存指定站点的 Wiki 机器人账号。该站点已有账号时提示先登出，登录失败时返回具体原因。

### `wiki-bot logout`

<CommandUsage usage="wiki-bot logout <apilink>" :params="['apilink=页面、站点或 API 地址']" permission="superuser" :aliases="['wiki_bot logout', 'wbot logout']" />

删除已保存的指定站点机器人账号。

### `wiki-bot toggle`

<CommandUsage usage="wiki-bot toggle (true|false)" :params="['true|false=启用或停用机器人账号']" permission="superuser" :aliases="['wiki_bot toggle', 'wbot toggle']" />

开启或关闭当前会话的 Wiki 机器人账号调用。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wiki-bot toggle true' },
    { role: 'bot', key: 'wiki.message.wiki-bot.toggle.enable' },
  ]"
/>

## ab、rc、newbie、user

### `ab`

<CommandUsage usage="ab [--legacy]" permission="public" :options="[{flag: '--legacy', desc: '强制使用文本模式。'}]" />

拉取默认 Wiki 的最近滥用日志。QQ 平台支持合并转发或渲染时优先返回转发消息或图片，其余情况返回纯文本。获取失败或权限不足时返回错误提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~ab --legacy' },
    {
      role: 'bot',
      lines: [
        '`https://zh.minecraft.wiki/w/Special:AbuseLog`',
        {
          parts: [
            '•',
            {
              key: 'wiki.message.ab.slice',
              params: {
                time: '2026-11-12 21:03:11',
                user: 'Griefer42',
                title: '草方块',
                action: 'edit',
                filter_name: '破坏性编辑',
                result: 'warn',
              },
            },
          ],
        },
      ],
    },
  ]"
/>

### `rc`

<CommandUsage usage="rc [--legacy]" permission="public" :options="[{flag: '--legacy', desc: '强制使用文本模式。'}]" />

拉取默认 Wiki 的最近更改，输出格式与异常处理同 <CommandInline command="ab" />。

示例：

<ChatExample
  :log="[
    '用户：~rc --legacy',
    '机器人：`https://zh.minecraft.wiki/w/Special:RecentChanges`\n•2026-11-12 21:02:45 - 草方块 .. (+128) .. Steve\n（修正笔误）',
  ]"
/>

### `newbie`

<CommandUsage usage="newbie" permission="public" />

列出默认 Wiki 的最新注册用户日志。

示例：

<ChatExample
  :log="[
    '用户：~newbie',
    '机器人：`https://zh.minecraft.wiki/w/Special:Log?type=newusers`\nNotch\nSteve\nAlex',
  ]"
/>

### `user`

<CommandUsage usage="user <username>" :params="['username=用户名，可带 InterWiki 前缀']" permission="public" />

查询 MediaWiki 用户资料（编辑数、用户组、性别与注册时间等）。`<username>` 支持已配置的 InterWiki 前缀，前缀未配置时将整段输入视作用户名。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~user Steve' },
    {
      role: 'bot',
      lines: [
        {
          parts: [
            { key: 'wiki.message.user.username' },
            'Steve | ',
            { key: 'wiki.message.user.edited_count' },
            '128',
          ],
        },
        { parts: [{ key: 'wiki.message.user.users_groups' }, '*、user'] },
        { parts: [{ key: 'wiki.message.user.gender' }, { key: 'message.unknown' }] },
        {
          parts: [
            { key: 'wiki.message.user.registration_time' },
            '2026 年 07 月 04 日 00:48:20 (UTC+8)',
          ],
        },
      ],
    },
  ]"
/>

## wikilog

### `wikilog add wiki`

<CommandUsage usage="wikilog add wiki <apilink>" :params="['apilink=页面、站点或 API 地址']" permission="superuser" />

将目标 Wiki 加入日志监控列表。地址无法解析时返回原因，已存在时返回操作失败的提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog add wiki https://zh.minecraft.wiki' },
    { role: 'bot', key: 'wikilog.message.config.wiki.success', params: { wiki: 'Minecraft Wiki (zh)' } },
  ]"
/>

### `wikilog reset wiki`

<CommandUsage usage="wikilog reset wiki <apilink>" :params="['apilink=页面、站点或 API 地址']" permission="superuser" />

将该站点的监控配置重置为默认值。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog reset wiki https://zh.minecraft.wiki' },
    { role: 'bot', key: 'wikilog.message.config.wiki.success', params: { wiki: 'Minecraft Wiki (zh)' } },
  ]"
/>

### `wikilog remove wiki`

<CommandUsage usage="wikilog remove wiki <apilink>" :params="['apilink=页面、站点或 API 地址']" permission="superuser" />

从监控列表中移除目标 Wiki，站点不在列表中时返回操作失败的提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog remove wiki https://zh.minecraft.wiki' },
    { role: 'bot', key: 'wikilog.message.config.wiki.success', params: { wiki: 'Minecraft Wiki (zh)' } },
  ]"
/>

### `wikilog enable`

<CommandUsage usage="wikilog enable <apilink> <logtype>" :params="['apilink=页面、站点或 API 地址', 'logtype=日志类型，ab、rc 或全名']" permission="superuser" />

开启指定类型的日志监控（`<logtype>` 取值参见下方 `wikilog list` 小节）。参数无效或站点未加入列表时返回失败提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog enable https://zh.minecraft.wiki ab' },
    {
      role: 'bot',
      key: 'wikilog.message.enable.log.success',
      params: { wiki: 'Minecraft Wiki (zh)', logtype: 'AbuseLog' },
    },
  ]"
/>

### `wikilog disable`

<CommandUsage usage="wikilog disable <apilink> <logtype>" :params="['apilink=页面、站点或 API 地址', 'logtype=日志类型，ab、rc 或全名']" permission="superuser" />

关闭指定类型的日志监控。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog disable https://zh.minecraft.wiki ab' },
    {
      role: 'bot',
      key: 'wikilog.message.enable.log.success',
      params: { wiki: 'Minecraft Wiki (zh)', logtype: 'AbuseLog' },
    },
  ]"
/>

### `wikilog filter set`

<CommandUsage usage="wikilog filter set <apilink> <logtype> ..." :params="['apilink=页面、站点或 API 地址', 'logtype=日志类型，ab、rc 或全名']" permission="superuser" />

为指定日志配置 1 条或多条正则过滤条件，省略条件时提示为空。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog filter set https://zh.minecraft.wiki ab 破坏' },
    {
      role: 'bot',
      key: 'wikilog.message.filter.set.success',
      params: { wiki: 'Minecraft Wiki (zh)', logtype: 'AbuseLog', filters: '破坏' },
    },
  ]"
/>

### `wikilog filter reset`

<CommandUsage usage="wikilog filter reset <apilink> <logtype>" :params="['apilink=页面、站点或 API 地址', 'logtype=日志类型，ab、rc 或全名']" permission="superuser" />

清空并重置指定类型日志的正则过滤条件。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog filter reset https://zh.minecraft.wiki ab' },
    {
      role: 'bot',
      key: 'wikilog.message.filter.set.success',
      params: { wiki: 'Minecraft Wiki (zh)', logtype: 'AbuseLog', filters: '*' },
    },
  ]"
/>

### `wikilog filter test`

<CommandUsage usage="wikilog filter test <filters> <example>" :params="['filters=匹配样本的正则表达式', 'example=用于匹配的样例文本']" permission="superuser" />

校验正则表达式能否匹配示例文本并返回起止位置，正则语法有误时提示匹配失败。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog filter test ^bot bot_test' },
    {
      role: 'bot',
      key: 'wikilog.message.filter.test.success',
      params: { start: 0, end: 3, string: 'bot' },
    },
  ]"
/>

### `wikilog filter example`

<CommandUsage usage="wikilog filter example <example>" :params="['example=待转换的 JSON 数据']" permission="superuser" />

将 JSON 数据格式化为过滤正则实际匹配的文本格式，非有效 JSON 时提示格式无效。

示例：

<ChatExample
  :log="[
    '用户：~wikilog filter example {&quot;user&quot;:&quot;Steve&quot;}',
    '机器人：user=Steve',
  ]"
/>

### `wikilog api get`

<CommandUsage usage="wikilog api get <apilink> <logtype>" :params="['apilink=页面、站点或 API 地址', 'logtype=日志类型，ab、rc 或全名']" permission="superuser" />

返回目标站点对应日志类型的 API 查询链接。

示例：

<ChatExample
  :log="[
    '用户：~wikilog api get https://zh.minecraft.wiki ab',
    '机器人：`https://zh.minecraft.wiki/api.php?action=query&list=abuselog&aflprop=user%7Ctitle%7Caction%7Cresult%7Cfilter%7Ctimestamp&afllimit=30`',
  ]"
/>

### `wikilog rcshow set`

<CommandUsage usage="wikilog rcshow set <apilink> ..." :params="['apilink=页面、站点或 API 地址']" permission="superuser" />

配置最近更改日志的 `rcshow` 筛选条件（可选值参见下方 `wikilog list` 小节），条件无效时返回错误提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog rcshow set https://zh.minecraft.wiki !bot !minor' },
    {
      role: 'bot',
      key: 'wikilog.message.rcshow.set.success',
      params: { wiki: 'Minecraft Wiki (zh)', rcshows: '!bot\n!minor' },
    },
  ]"
/>

### `wikilog rcshow reset`

<CommandUsage usage="wikilog rcshow reset <apilink>" :params="['apilink=页面、站点或 API 地址']" permission="superuser" />

清除最近更改日志的 `rcshow` 筛选条件。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog rcshow reset https://zh.minecraft.wiki' },
    {
      role: 'bot',
      key: 'wikilog.message.rcshow.set.success',
      params: { wiki: 'Minecraft Wiki (zh)', rcshows: '' },
    },
  ]"
/>

### `wikilog bot enable`

<CommandUsage usage="wikilog bot enable <apilink>" :params="['apilink=页面、站点或 API 地址']" permission="superuser" />

允许监控任务使用已保存的 Wiki 机器人账号拉取日志。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog bot enable https://zh.minecraft.wiki' },
    { role: 'bot', key: 'wikilog.message.config.wiki.success', params: { wiki: 'Minecraft Wiki (zh)' } },
  ]"
/>

### `wikilog bot disable`

<CommandUsage usage="wikilog bot disable <apilink>" :params="['apilink=页面、站点或 API 地址']" permission="superuser" />

停用监控任务使用 Wiki 机器人账号拉取日志。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog bot disable https://zh.minecraft.wiki' },
    { role: 'bot', key: 'wikilog.message.config.wiki.success', params: { wiki: 'Minecraft Wiki (zh)' } },
  ]"
/>

### `wikilog keepalive enable`

<CommandUsage usage="wikilog keepalive enable <apilink>" :params="['apilink=页面、站点或 API 地址']" permission="superuser" />

开启 Wiki 机器人账号的登录态保活检查。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog keepalive enable https://zh.minecraft.wiki' },
    { role: 'bot', key: 'wikilog.message.config.wiki.success', params: { wiki: 'Minecraft Wiki (zh)' } },
  ]"
/>

### `wikilog keepalive disable`

<CommandUsage usage="wikilog keepalive disable <apilink>" :params="['apilink=页面、站点或 API 地址']" permission="superuser" />

关闭 Wiki 机器人账号的登录态保活检查。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog keepalive disable https://zh.minecraft.wiki' },
    { role: 'bot', key: 'wikilog.message.config.wiki.success', params: { wiki: 'Minecraft Wiki (zh)' } },
  ]"
/>

### `wikilog note set`

<CommandUsage usage="wikilog note set <apilink> ..." :params="['apilink=页面、站点或 API 地址']" permission="superuser" />

为监控站点设置别名备注，推送时以备注替代原站点名称。站点未在监控列表中时返回失败提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog note set https://zh.minecraft.wiki 主站' },
    {
      role: 'bot',
      key: 'wikilog.message.note.success',
      params: { wiki: 'Minecraft Wiki (zh)', note: '主站' },
    },
  ]"
/>

### `wikilog note remove`

<CommandUsage usage="wikilog note remove <apilink>" :params="['apilink=页面、站点或 API 地址']" permission="superuser" />

清除目标监控站点的备注。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog note remove https://zh.minecraft.wiki' },
    {
      role: 'bot',
      key: 'wikilog.message.note.success',
      params: { wiki: 'Minecraft Wiki (zh)', note: '' },
    },
  ]"
/>

### `wikilog list`

<CommandUsage usage="wikilog list" permission="superuser" />

汇总展示所有已监控 Wiki 的当前配置。

公共参数取值：

- **`logtype`**：`ab` / `abuselog` / `AbuseLog`（滥用日志），或 `rc` / `recentchanges` / `RecentChanges`（最近更改）。
- **最近更改筛选条件（`rcshow`）**：正向条件支持 `anon`、`autopatrolled`、`bot`、`minor`、`patrolled`、`redirect`、`unpatrolled`，前 6 项均可以添加 `!` 前缀表示排除（例如 `!bot`、`!minor`）。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~wikilog list' },
    {
      role: 'bot',
      lines: [
        'https://zh.minecraft.wiki/api.php:',
        { parts: [{ key: 'wikilog.message.list.abuselog' }, { key: 'wikilog.message.enabled' }] },
        { key: 'wikilog.message.filters' },
        '&quot;破坏&quot;',
        { parts: [{ key: 'wikilog.message.recentchanges' }, { key: 'wikilog.message.enabled' }] },
        { key: 'wikilog.message.filters' },
        '&quot;!bot&quot;',
        { key: 'wikilog.message.rcshow' },
        '&quot;!bot&quot; &quot;!minor&quot;',
        { parts: [{ key: 'wikilog.message.usebot' }, { key: 'wikilog.message.disabled' }] },
        { parts: [{ key: 'wikilog.message.note' }, '主站'] },
      ],
    },
  ]"
/>

## weekly

### `weekly`

<CommandUsage usage="weekly" permission="public" />

获取中文 Minecraft Wiki 的当周推荐页面，QQ 平台附带条目配图。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~weekly' },
    {
      role: 'bot',
      parts: [
        {
          key: 'weekly.message.prompt',
          params: {
            text: '苔藓块（Moss Block）是一种生成于繁茂洞穴、能在骨粉的作用下快速蔓延的植物方块。……',
          },
        },
        {
          key: 'weekly.message.link',
          params: {
            img: '`https://zh.minecraft.wiki/images/Moss_Block_JE1_BE1.png`',
            article: '`https://zh.minecraft.wiki/w/苔藓块`',
            link: '`https://zh.minecraft.wiki/w/Minecraft_Wiki:特色条目/Minecraft/2026#第46周`',
          },
        },
      ],
    },
  ]"
/>

### `weekly image`

<CommandUsage usage="weekly image" permission="public" />

返回当周推荐页面的网页截图。

示例：

<ChatExample
  :log="[
    '用户：~weekly image',
    '机器人：![每周页面截图](weekly-image-example.webp)',
  ]"
/>

### `weekly teahouse`

<CommandUsage usage="weekly teahouse" permission="public" />

获取最新一期茶馆周报文本。

示例：

<ChatExample
  :log="[
    '用户：~weekly teahouse',
    '机器人：茶馆周报第 46 期\n\n……',
  ]"
/>

### `weekly teahouse image`

<CommandUsage usage="weekly teahouse image" permission="public" />

返回最新一期茶馆周报的网页截图。

## RSS

`weekly-rss` 与 `teahouse-weekly-rss` 通过定时任务推送订阅内容：

- `weekly-rss`：每周一 9:00 推送中文 Minecraft Wiki 的每周页面。
- `teahouse-weekly-rss`：每周一 9:30 推送茶馆周报。

机器人会按目标会话的语言设置发送简体中文或繁体中文版本，在 QQ 平台中以图片形式发送。

### 每周页面订阅

QQ 平台将整条每周页面推送渲染为图片，其他平台直接发送文字与链接。

示例：

<ChatExample
  caption="示例内容随当周页面变化"
  :messages="[
    { role: 'user', text: '~module enable weekly-rss' },
    { role: 'bot', key: 'core.message.module.enable.success', params: { module: 'weekly-rss' } },
    { role: 'divider', text: '' },
    {
      role: 'bot',
      lines: [
        { key: 'weekly_rss.message', params: { prefix: '~' } },
        {
          parts: [
            {
              key: 'weekly.message.prompt',
              params: {
                text: '苔藓块（Moss Block）是一种生成于繁茂洞穴、能在骨粉的作用下快速蔓延的植物方块。……',
              },
            },
            {
              key: 'weekly.message.link',
              params: {
                img: '`https://zh.minecraft.wiki/images/Moss_Block_JE1_BE1.png`',
                article: '`https://zh.minecraft.wiki/w/苔藓块`',
                link: '`https://zh.minecraft.wiki/w/Minecraft_Wiki:特色条目/Minecraft/2026#第46周`',
              },
            },
          ],
        },
      ],
    },
  ]"
/>

### 茶馆周报订阅

启用后每周定时推送最新一期茶馆周报。

示例：

<ChatExample
  caption="示例内容随当周推送变化"
  :messages="[
    { role: 'user', text: '~module enable teahouse-weekly-rss' },
    {
      role: 'bot',
      key: 'core.message.module.enable.success',
      params: { module: 'teahouse-weekly-rss' },
    },
    { role: 'divider', text: '' },
    {
      role: 'bot',
      lines: [
        { key: 'weekly_rss.message.teahouse-weekly-rss', params: { prefix: '~' } },
        '茶馆周报 26w46a',
        '茶馆周报更新了如下内容：',
        '  * 上周的Minecraft新闻',
        '    * Java版快照26.4-snapshot-7',
        '    * 基岩版测试版26.70.23',
        '  * ……',
      ],
    },
  ]"
/>
