# github

此模块用于查询 GitHub 仓库、用户或组织的信息，也支持按照关键词搜索仓库。仓库结果包含 Star 数、Fork 数、语言与许可证。用户结果包含关注数、公开仓库数与最近活跃时间。

## 命令

### `github`

<CommandUsage usage="github <name>" :params="['name=仓库全名或用户名']" permission="public" :aliases="['gh']" />

此命令用于按照参数格式自动识别对象类型。参数包含 `/` 时查询仓库，未包含 `/` 时查询用户或组织。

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

此命令用于查询仓库的 Star 数、Fork 数、语言与许可证，并附带 OpenGraph 预览图。仓库不存在时返回未找到仓库的提示。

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

此命令用于查询用户或组织的关注数、公开仓库数与最近活跃时间。目标用户或组织不存在时，命令返回未找到用户的提示。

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

此命令用于按照关键词搜索仓库，最多列出 5 条结果。未检索到匹配项时返回未找到仓库的提示。

<ChatExample
  :messages="[
    { role: 'user', text: '~github search python' },
    { role: 'bot', lines: [{ key: 'github.message.search' }, 'python/cpython: https://github.com/python/cpython', 'python/peps: https://github.com/python/peps'] },
  ]"
/>
