# minecraft-news

此模块用于定时推送 Minecraft 官网新闻与 Minecraft Feedback 更新记录。该包提供 `minecraft-news` 与 `feedback-news` 2 个推送模块。

## 推送

管理员可以在目标会话中执行 <CommandInline command="module enable minecraft-news" /> 或 <CommandInline command="module enable feedback-news" /> 启用对应模块。2 个模块互为推荐模块，启用其中一个时，机器人会提示启用另一个。

启用后，机器人通过定时任务每 600 秒检查一次更新。各模块的推送内容如下：

- `minecraft-news`：推送 Minecraft 官网文章的标题、摘要、链接与封面图片。
- `feedback-news`：推送 Minecraft Feedback 中 `beta` 与 `article` 2 个分区的文章名称与链接。

推送去重规则如下：

- `minecraft-news`：按文章标题去重。首次检查时会将现有文章标题记录为初始状态，此后仅推送新发布的文章。
- `feedback-news`：按文章名称去重。首次检查时会直接推送尚未记录的文章。

## 推送示例

### 官网新闻

以下示例展示启用模块后推送 Minecraft 官网新闻的效果：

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

以下示例展示启用模块后推送 Minecraft Feedback 更新记录的效果：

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

`mcv-rss` 检测到 Minecraft：Java 版发布新版本，且对应更新日志的标题尚未记录时，会向启用了 `minecraft-news` 的会话追加一条更新日志。以下示例展示更新日志的推送效果：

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
