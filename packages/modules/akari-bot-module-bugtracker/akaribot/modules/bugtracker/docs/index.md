# bugtracker

此模块可以按漏洞编号查询 Mojira（Mojang 漏洞追踪器）中的记录。查询结果包含标题、类型、状态、项目、优先级、解决结果与关联版本，并提供原文链接与页面截图。简体中文会话还会附带 spx 社区翻译。

## 命令

### `bugtracker`

<CommandUsage usage="bugtracker <mojiraid>" :params="['mojiraid=Mojira 漏洞编号，含项目前缀']" permission="public" :aliases="['bug']" />

此命令用于查询漏洞编号对应的记录。`<mojiraid>` 的格式必须为 `<项目前缀>-<数字>`，例如 `MCPE-123456`。

说明：

- 编号格式无效时，机器人会返回编号无效的提示。
- 若项目或漏洞不存在，或者漏洞处于隐私状态，机器人会返回获取失败的提示。
- 若 Mojira 接口返回服务器错误，机器人会提示稍后重试。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~bugtracker MCPE-123456' },
    {
      role: 'bot',
      lines: [
        '[MCPE-123456] Large Mouse Input Lag.',
        { key: 'bugtracker.message.field.type_status', params: { type: 'Bug', status: 'Resolved' } },
        { key: 'bugtracker.message.field.resolution', params: { resolution: 'Duplicate' } },
        '![漏洞页面截图](bugtracker-example.webp)',
      ],
    },
  ]"
/>

## 正则触发

消息以漏洞编号或 Mojira 链接开头时，机器人会自动查询对应记录。此规则支持以下输入形式：

- 纯编号，例如 `MCPE-123456`。
- 方括号包裹的编号，例如 `[MCPE-123456]`。
- 完整链接，例如 `https://bugs.mojang.com/browse/MCPE/issues/MCPE-123456`。

支持识别的项目前缀为 `BDS`、`MCPE`、`MCD`、`MCL`、`MCLG`、`REALMS`、`MC`、`WEB`，不区分大小写。单条消息最多处理前 5 个匹配项。
