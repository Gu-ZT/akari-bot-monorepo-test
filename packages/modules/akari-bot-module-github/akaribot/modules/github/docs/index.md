# github

此模块用于查询 GitHub 仓库、用户或组织的信息，也支持按关键词搜索仓库。仓库结果包含 Star 数、Fork 数、语言与许可证等信息。用户结果包含关注者数、公开仓库数与最近活跃时间等信息。

## 命令

### `github`

<CommandUsage usage="github <name>" :params="['name=仓库全名或用户名']" permission="public" :aliases="['gh']" />

此命令用于查询 GitHub 仓库、用户或组织信息，并按参数格式自动识别查询对象。

说明：

- `<name>` 包含 `/` 时，按 `所有者/仓库名称` 查询仓库信息，结果与 <CommandInline command="github repo" /> 相同。
- `<name>` 未包含 `/` 时，按用户名或组织名称查询公开资料，结果与 <CommandInline command="github user" /> 相同。
- 未找到对应的仓库、用户或组织时，返回目标不存在的提示。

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

此命令用于查询指定 GitHub 仓库的详细信息。

说明：

- `<name>` 为 `所有者/仓库名称` 格式的仓库全名。
- 返回内容包含仓库名称、ID、Star 数、Fork 数、订阅数、语言、许可证、创建与更新时间及仓库链接，并附带 OpenGraph 预览图。
- 若仓库存在简介、主页、镜像地址或 Fork 来源，结果中会一并展示。
- 目标仓库不存在时，返回未找到仓库的提示。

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

此命令用于查询指定 GitHub 用户或组织的公开资料。

说明：

- `<name>` 为 GitHub 用户名或组织名称。
- 返回内容包含账号类型、关注者数、正在关注数、公开仓库数、公开 Gist 数、账号创建时间、最近活跃时间及主页链接。
- 若该用户或组织包含简介、公司、所在地、网站、Twitter 账号或求职状态等公开信息，结果中会一并展示。
- 未找到对应的用户或组织时，返回目标不存在的提示。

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

此命令用于按关键词搜索 GitHub 仓库。

说明：

- `<keyword>` 为仓库搜索关键词。
- 结果按仓库全名与链接逐行展示，单次最多列出 5 条结果。匹配数量超过 5 条时，结果末尾会附带折叠提示。
- 无匹配仓库时，返回未找到结果的提示。

示例：

<ChatExample
  :messages="[
    { role: 'user', text: '~github search python' },
    { role: 'bot', lines: [{ key: 'github.message.search' }, 'python/cpython: https://github.com/python/cpython', 'python/peps: https://github.com/python/peps'] },
  ]"
/>
