# bugtracker

按编号查询 Mojira（Mojang 漏洞追踪器）记录，返回标题、类型、状态、项目、优先级、解决结果、关联版本、原文链接与页面截图。简体中文会话还会附带 spx 社区翻译。

## 命令

### `bugtracker`

<CommandUsage usage="bugtracker <mojiraid>" :params="['mojiraid=Mojira 漏洞编号，含项目前缀']" permission="public" :aliases="['bug']" />

查询指定漏洞编号的详情。`<mojiraid>` 格式为 `<项目前缀>-<数字>`（例如 `MCPE-123456`）。

- 格式错误时提示编号无效。
- 项目或漏洞不存在，或漏洞设为隐私时，返回获取失败提示。
- Mojira 接口返回服务器错误时，提示稍后重试。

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

消息以漏洞编号或 Mojira 链接开头时会自动触发查询，支持 3 种写法：

- 纯编号，例如 `MCPE-123456`。
- 方括号包裹的编号，例如 `[MCPE-123456]`。
- 完整链接，例如 `https://bugs.mojang.com/browse/MCPE/issues/MCPE-123456`。

可识别的项目前缀为 `BDS`、`MCPE`、`MCD`、`MCL`、`MCLG`、`REALMS`、`MC`、`WEB`（不区分大小写）。单条消息最多处理前 5 个匹配项。
