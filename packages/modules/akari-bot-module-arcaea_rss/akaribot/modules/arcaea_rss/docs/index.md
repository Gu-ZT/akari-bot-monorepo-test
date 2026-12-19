# arcaea-rss

此模块用于定时检查 Arcaea 的官方安装包信息，发现新版本时向已启用此模块的会话推送版本号与下载地址。

## 推送

管理员在需要接收推送的会话中执行 <CommandInline command="module enable arcaea-rss" /> 启用此模块。此后，后台定时任务会在发现新版本时自动发送推送消息，同一版本仅推送一次。

## 推送示例

<ChatExample
  :messages="[
    { role: 'user', text: '~module enable arcaea-rss' },
    { role: 'bot', key: 'core.message.module.enable.success', params: { module: 'arcaea-rss' } },
    { role: 'divider', text: '' },
    { role: 'bot', key: 'arcaea_rss.message.updated', params: { version: '7.1.0c', url: 'https://arcaea-static.lowiro-cdn.net/yx9cMtoKHbSIS_0805gPpbsFwtCeSYQlwVHyWMPsB-l9plprHqnNVj-emkzbz4qQODR3HJu1kBFQjBQNFL9c2sk-xitdJbeEUp-O03eeOfBYH3VW7st36NJxzHGWsLOqv0OfW7O-vlCNTVA?filename=arcaea_7.1.0c.apk' } },
  ]"
/>
