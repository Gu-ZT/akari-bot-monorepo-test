---
order: 60
---

# features

查看当前会话的能力标志，全模块需要超级用户权限。

## 命令

### `features`

<CommandUsage usage="features" permission="superuser" />

逐项列出当前会话的能力标志，同时主动获取同一场景的会话作对照，存在差异的项以 `*` 标记。

主动获取失败时，主动会话列展示为未知。各字段定义来自 `Features`，参见[适配器开发](../../../core/docs/adapter-development.md)。

<ChatExample
  :messages="[
    { role: 'user', text: '~features' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.features.prompt', params: { target: 'QQ|Group' } },
        { parts: ['support_image: ', { key: 'message.yes' }, ' / ', { key: 'message.yes' }] },
        { parts: ['support_audio: ', { key: 'message.no' }, ' / ', { key: 'message.no' }] },
      ],
    },
  ]"
/>
