# arcaea-rss

定时轮询 Arcaea 官方安装包信息，检测到新版本后向已启用的会话推送版本号与下载地址。

## 推送

管理员在目标会话执行 <CommandInline command="module enable arcaea-rss" /> 即可订阅。后台任务发现版本更新时自动推送，同一版本仅推送 1 次。

## 推送示例

<ChatExample
  :messages="[
    { role: 'user', text: '~module enable arcaea-rss' },
    { role: 'bot', key: 'core.message.module.enable.success', params: { module: 'arcaea-rss' } },
    { role: 'divider', text: '' },
    { role: 'bot', key: 'arcaea_rss.message.updated', params: { version: '7.1.0c', url: 'https://arcaea-static.lowiro-cdn.net/yx9cMtoKHbSIS_0805gPpbsFwtCeSYQlwVHyWMPsB-l9plprHqnNVj-emkzbz4qQODR3HJu1kBFQjBQNFL9c2sk-xitdJbeEUp-O03eeOfBYH3VW7st36NJxzHGWsLOqv0OfW7O-vlCNTVA?filename=arcaea_7.1.0c.apk' } },
  ]"
/>
