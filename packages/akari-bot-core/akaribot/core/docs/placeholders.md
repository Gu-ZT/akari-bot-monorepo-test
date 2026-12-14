# 占位符

本文介绍 KE 码、I18N 标记与 AT 码的适用场景、语法格式、解析顺序与转义规则。阅读前建议先通过[消息 API](message-api.md)了解标准 Python 消息元素。

## 适用场景

在模块代码中，应优先使用 Python 消息元素类（如 `Image`、`I18NContext`、`Mention`）构造消息链。

仅当需要在纯文本、配置文件或本地化文案中内嵌富媒体或提及元素时，才使用占位符。

三种占位符的分工如下：

| 占位符 | 语法形式 | 用途 |
| --- | --- | --- |
| KE 码 | `[KE:类型,参数=值]` | 在文本中插入图片、语音、卡片、按钮等独立消息元素 |
| I18N 标记 | `{I18N:键名,参数=值}` | 在纯文本行内直接替换为指定本地化键的翻译结果 |
| AT 码 | `<AT:客户端\|用户 ID>` | 在文本行内提及指定用户，由平台适配器发送时渲染 |

<NoticeBox type="warning" title="解析顺序与嵌套">

纯文本先由 `Locale.t_str()` 替换 I18N 标记，再由 `match_kecode()` 解析 KE 码。AT 码不参与这两步，由平台适配器在发送时渲染。

KE 码与 I18N 标记可以互相嵌套，参数值中的结构字符必须按本页的转义规则处理。

</NoticeBox>

## KE 码

语法为 `[KE:元素类型,参数1=值1,参数2=值2]`。元素类型不区分大小写，参数间用逗号分隔，解析后作为独立消息元素插入。

```text
[KE:plain,text=hello]
[KE:image,path=https://example.com/a.png]
[KE:mention,userid=QQ|123456]
[KE:button,show=确定,value=confirm,permission=all]
```

支持的元素类型与参数：

| 类型 | 参数 |
| --- | --- |
| `plain` | `text` 必填，可选 `disable_joke=1`、`allow_parse=0` |
| `markdown` | 同 `plain`，按 Markdown 渲染，平台不支持时降级为纯文本 |
| `image` | `path` 必填（支持 URL、`file://`、`base64://` 与 data URI），可选 `headers`（Base64 JSON）、`max_h`、`allow_split=0` |
| `audio` / `video` | `path` 必填，本地文件路径 |
| `card` | `title`、`description`、`url`、`pic_url` 均可选，渲染为图文卡片 |
| `i18n` | `i18nkey` 必填，其余键作为翻译参数，可选 `fallback=0`、`locale_failed_prompt=0`、`disable_joke=1` |
| `mention` | `userid` 必填，格式为 `客户端\|用户 ID`（行内提及请改用 AT 码） |
| `url` | `text` 必填，可选 `trusted=1` 或 `trusted=0` |
| `action_text` | `text` 必填，可选 `show`、`reference=1`、`show_on_fallback=0`、`quote_on_fallback=1` |
| `button` | `show`、`value` 必填，可选 `reply_id`、`permission=all`（默认仅发送者可点击）、`click_limit`（`0` 表示不限次数） |
| `button_frame` | `data` 必填，按钮行数组的 URL 编码 JSON（建议由 `ButtonFrameElement.kecode()` 生成） |

说明：

- 所有参数值解析前都会执行 HTML 实体反转义。`plain`、`markdown`、`card`、`url`、`action_text` 与按钮的文本参数还会执行 URL 解码。
- 参数值中应避免直接出现 `[KE:`，否则解析器扫描消息块时会在该处提前截断。

## I18N 标记

语法为 `{I18N:键名,参数1=值1,参数2=值2}`，由 `Locale.t_str()` 递归展开（深度上限 10 层）：

```text
{I18N:core.message.brackets,msg=test}
```

说明：

- 键名不可包含空白字符、逗号或花括号。参数名必须匹配 `\w+`，参数值不可直接包含逗号（使用 `&#44;` 转义）。
- `{I18N:...}` 在字符串内执行行内替换，`[KE:i18n]` 则生成独立的 `I18NContextElement`。在 Python 代码中推荐直接使用 `I18NContext("键名", ...)`。

## AT 码

语法为 `<AT:客户端|用户 ID>` 或 `<@:客户端|用户 ID>`，支持在中间附带子平台段（解析时提取最后一段作为用户 ID）：

```text
<AT:QQ|123456>
<@:Discord|123456>
<AT:QQ|guild|123456>
```

说明：

- 可使用 `~bind whoami` 查看当前账号的完整 ID（格式为 `客户端|子平台（可选）|平台 ID`）。
- 客户端与当前平台不一致时原样保留文本，用户 ID 非纯数字时按全体提及处理。
- 相邻的 AT 码会合并为一次提及（仅保留最后一个 ID），需要分别提及时请在两者间插入文本分隔。

## 转义规则

拼接用户输入或包含特殊符号的参数值时，必须将结构字符转换为 HTML 实体：

| 字符 | 实体 |
| --- | --- |
| `&` | `&amp;` |
| `,` | `&#44;` |
| `[` / `]` | `&#91;` / `&#93;` |
| `{` / `}` | `&#123;` / `&#125;` |
| `<` / `>` | `&lt;` / `&gt;` |

```text
[KE:plain,text=&#91;示例&#93;&#44;含逗号]
{I18N:core.message.brackets,msg=a&#44;b}
```

AT 码不支持转义语法，ID 中应避免包含 `|` 与 `>`。Python 代码中可调用 `escape_special_char()` 对 KE 码参数执行转义。

## 相关文档

- Python 消息元素的构造方式，参见[消息 API](message-api.md#消息元素)。
- 本地化键与语言文件的维护方式，参见[本地化](i18n.md)。
