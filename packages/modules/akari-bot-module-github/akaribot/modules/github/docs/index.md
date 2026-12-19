# github

查询 GitHub 仓库、用户或组织的公开信息，并支持按关键词检索仓库。

## 命令

### `github`

<CommandUsage usage="github <name>" :params="['name=仓库全名或用户名']" permission="public" :aliases="['gh']" />

按参数格式自动分派查询。目标不存在时返回对应提示。

- 含 `/`：按 `所有者/仓库名称` 查询仓库，结果同 <CommandInline command="github repo" />。
- 不含 `/`：按用户名或组织名称查询公开资料，结果同 <CommandInline command="github user" />。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~github python/cpython' },
    {
      role: 'bot',
      lines: [
        'python/cpython (81598961)',
        { key: 'github.message.repo.stats', params: { forks: 32000, stars: 66000, watchers: 2100 } },
        { key: 'github.message.repo.meta', params: { language: 'Python', license: 'MIT' } },
        {
          key: 'github.message.repo.time',
          params: {
            created: { key: 'github.message.time_ago.days', params: { count: 3280 } },
            updated: { key: 'github.message.time_ago.hours', params: { count: 2 } },
          },
        },
        'https://github.com/python/cpython',
      ],
    },
  ]"
/>

### `github repo`

<CommandUsage usage="github repo <name>" :params="['name=仓库全名，格式为所有者/名称']" permission="public" :aliases="['gh repo']" />

查看指定仓库的详情，并附带 OpenGraph 预览图。目标仓库不存在时提示未找到。

- 基础字段涵盖仓库名称、ID、Star 数、Fork 数、订阅数、语言、许可证、创建与更新时间及仓库链接。
- 若仓库填写了简介、主页、镜像地址或存在 Fork 来源，也会一并列出。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~github repo tiangolo/fastapi' },
    {
      role: 'bot',
      lines: [
        'tiangolo/fastapi (160919119)',
        'FastAPI framework, high performance, easy to learn, fast to code, ready for production',
        { key: 'github.message.repo.stats', params: { forks: 6500, stars: 85000, watchers: 1300 } },
        { key: 'github.message.repo.meta', params: { language: 'Python', license: 'MIT' } },
        {
          key: 'github.message.repo.time',
          params: {
            created: { key: 'github.message.time_ago.days', params: { count: 2680 } },
            updated: { key: 'github.message.time_ago.minutes', params: { count: 15 } },
          },
        },
        'https://github.com/tiangolo/fastapi',
        '![仓库预览图](github-repo-example.png)',
      ],
    },
  ]"
/>

### `github user`

<CommandUsage usage="github user <name>" :params="['name=用户名或组织名']" permission="public" :aliases="['gh user']" />

查看用户或组织的公开资料。未找到目标时返回不存在提示。

- 基础字段涵盖账号类型、关注者数、正在关注数、公开仓库数、公开 Gist 数、创建时间、最近活跃时间及主页链接。
- 若账号公开了简介、公司、所在地、网站、Twitter 账号或求职状态，也会一并展示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~github user torvalds' },
    {
      role: 'bot',
      lines: [
        { key: 'github.message.user.header', params: { login: 'torvalds', name: 'Linus Torvalds', id: 1024025 } },
        { key: 'github.message.user.stats', params: { type: 'User', followers: 234000, following: 0 } },
        { key: 'github.message.user.counts', params: { repos: 8, gists: 0 } },
        { key: 'github.message.user.created', params: { created: { key: 'github.message.time_ago.days', params: { count: 5500 } } } },
        { key: 'github.message.user.updated', params: { updated: { key: 'github.message.time_ago.hours', params: { count: 6 } } } },
        'https://github.com/torvalds',
      ],
    },
  ]"
/>

### `github search`

<CommandUsage usage="github search <keyword>" :params="['keyword=仓库搜索关键词']" permission="public" :aliases="['gh search']" />

按关键词搜索 GitHub 仓库，无匹配时返回未找到提示。

结果按仓库全名与链接逐行输出，单次最多列出 5 条。匹配总数超过 5 条时会在末尾附带折叠提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~github search python' },
    { role: 'bot', lines: [{ key: 'github.message.search' }, 'python/cpython: https://github.com/python/cpython', 'python/peps: https://github.com/python/peps'] },
  ]"
/>
