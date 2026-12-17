# minecraft-news

此模块用于定时推送 Minecraft 官网新闻与 Minecraft Feedback 更新记录。此包提供 `minecraft-news` 与 `feedback-news` 2 个推送模块。

## 推送

2 个模块均不提供聊天命令，推送消息全部通过定时任务触发：

- `minecraft-news` 推送官网文章的标题、摘要、链接与封面图片。
- `feedback-news` 推送 Feedback 的 `beta` 与 `article` 2 个分区的文章名称与链接。

## 推送示例

### 官网新闻

<ChatExample
  :messages="[
    { role: 'user', text: '~module enable minecraft-news feedback-news' },
    { role: 'bot', key: 'core.message.module.enable.success', params: { module: 'minecraft-news' } },
    { role: 'bot', key: 'core.message.module.enable.success', params: { module: 'feedback-news' } },
    { role: 'divider', text: '' },
    {
      role: 'bot',
      lines: [
        {
          parts: [
            {
              key: 'minecraft_news.message.minecraft-news',
              params: {
                title: 'Marketplace Spotlight: The Sound Effects Edition',
                desc: 'Welcome to the loudest article you\'ve ever read',
              },
            },
            'https://www.minecraft.net/en-us/article/marketplace-spotlight-sound-effects',
          ],
        },
        '![文章封面](minecraft-news-example.jpg)',
      ],
    },
  ]"
/>

### Feedback 更新

<ChatExample
  :messages="[
    { role: 'user', text: '~module enable minecraft-news feedback-news' },
    { role: 'bot', key: 'core.message.module.enable.success', params: { module: 'minecraft-news' } },
    { role: 'bot', key: 'core.message.module.enable.success', params: { module: 'feedback-news' } },
    { role: 'divider', text: '' },
    {
      role: 'bot',
      parts: [
        {
          key: 'minecraft_news.message.feedback-news',
          params: { name: 'Minecraft Beta & Preview - 26.70.24' },
        },
        'https://feedback.minecraft.net/hc/en-us/articles/50285693907213-Minecraft-Beta-Preview-26-70-24',
      ],
    },
  ]"
/>

### 更新日志

`mcv-rss` 检测到 Java 版发布了新版本，并且更新日志的标题尚未记录时，会向启用了 `minecraft-news` 的会话追加一条更新日志。示例：

<ChatExample
  :messages="[
    {
      role: 'bot',
      key: 'minecraft_news.message.update_log',
      params: {
        version: '26.4-snapshot-8',
        article: 'https://www.minecraft.net/en-us/article/minecraft-26-4-snapshot-8',
      },
    },
  ]"
/>
