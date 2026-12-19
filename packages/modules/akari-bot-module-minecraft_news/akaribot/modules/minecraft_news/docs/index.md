# minecraft-news

每 600 秒轮询 1 次 Minecraft 官网新闻与 Minecraft Feedback 更新记录，本包提供 `minecraft-news` 与 `feedback-news` 2 个推送模块。

## 推送

管理员在目标会话中执行 <CommandInline command="module enable minecraft-news" /> 或 <CommandInline command="module enable feedback-news" /> 即可订阅。2 个模块互为推荐，启用其一时机器人会提示一并启用另一个。

- `minecraft-news`：推送官网文章标题、摘要、链接与封面图片，按标题去重。首次检查仅记录现有文章标题作为基准，后续推送新增文章。
- `feedback-news`：推送 `beta` 与 `article` 2 个分区的文章名称与链接，按文章名称去重。首次检查会直接推送未记录的文章。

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

`mcv-rss` 检测到 Java 版新版本且对应更新日志标题尚未记录时，会向已启用 `minecraft-news` 的会话追加一条更新日志链接：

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
