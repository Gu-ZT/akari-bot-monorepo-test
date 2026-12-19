# bilibili

按 BV 号、AV 号或短链接查询哔哩哔哩视频信息，同时支持聊天消息自动识别。

默认返回标题、分区、UP 主与发布时间。加上 `-i` 选项后，结果会补充 UP 主粉丝数、视频简介以及播放、弹幕、评论、点赞、投币、收藏和分享数据。

## 命令

### `bilibili`

<CommandUsage :usage="['bilibili <bid> [-i]', 'bilibili <bid>']" :params="['bid=视频 BV 号或 AV 号']" permission="public" :options="[{flag: '-i', desc: '获取详细信息。'}]" :aliases="['bili']" />

按视频编号查询单个视频。

- `<bid>` 需以 `BV` 或 `AV` 开头，不区分大小写（例如 `av123456`）。
- 在 Discord 平台固定输出包含详细信息的 Embed 卡片，频道会话不支持 `-i` 选项。其他平台输出封面图片、视频链接与文本信息。
- 详细信息与 Embed 卡片中的视频简介会在 100 个字符处截断。
- 视频包含多个分 P 时，详细信息与 Embed 卡片会在标题后标注分 P 数量。
- 编号无效、视频不存在、获取失败或触发风控拦截时，分别返回对应提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~bilibili BV1aTWm6jEL8' },
    { role: 'bot', key: 'bilibili.message', params: { title: '《原神》过场动画-「岩与契约」', tname: '手机游戏', owner: '原神', time: '2024-02-01 12:00:00' } },
  ]"
/>

## 正则触发

聊天消息命中规则后，机器人会逐条查询并回复结果。单条消息内，每条规则最多处理前 5 个匹配项。

- `av` 后接数字：按 AV 号查询，不区分大小写。
- `BV` 后接 10 位字符：按 BV 号查询。
- `b23.tv`、`bili22.cn`、`bili33.cn`、`bili2233.cn` 短链接：支持带协议前缀，先解析跳转地址再查询。

前 2 条规则仅作用于纯文本消息，短链接规则同时适用于图文消息。触发短链接规则时不会显示“正在输入”状态，解析失败则静默跳过。
