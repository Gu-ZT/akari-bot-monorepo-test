---
order: 50
---

# about

输出机器人的简介、版本、制作人员、权限配置链接与运行状态。

## 简介与版本

### `about`

<CommandUsage usage="about" permission="public" />

展示机器人简介、仓库与反馈链接，以及制作人员入口。配图来自品牌资产，链接读取自 `repo_url`、`issue_url` 与 `donate_url`。支持按钮交互的平台会将其渲染为按钮。

<ChatExample
  :messages="[
    { role: 'user', text: '~about' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.about.introduction' },
        { parts: [{ key: 'core.message.about.button.repository' }, '：https://github.com/Teahouse-Studios/akari-bot'] },
      ],
    },
  ]"
/>

### `about version`

<CommandUsage usage="about version" permission="public" :aliases="['version']" />

查看当前运行版本。版本号未知时返回提示。

从源码运行时附带提交链接，正式发布版本附带发行标签链接，是否附带由 `enable_commit_url` 控制。

<ChatExample
  :messages="[
    { role: 'user', text: '~about version' },
    {
      role: 'bot',
      lines: [
        { key: 'core.message.about.version', params: { version: '`1a2b3c4`' } },
        'https://github.com/Teahouse-Studios/akari-bot/commit/1a2b3c4',
      ],
    },
  ]"
/>

### `about credits`

<CommandUsage usage="about credits" permission="public" />

查看制作人员名单。品牌资产缺少名单文件或内容为空时，提示该功能不可用。

<ChatExample
  :messages="[
    { role: 'user', text: '~about credits' },
    {
      role: 'bot',
      lines: [
        { parts: ['```', { key: 'core.message.about.credits' }] },
        'Teahouse Studios',
        'AkariBot Contributors',
        '```',
      ],
    },
  ]"
/>

## 权限与运行状态

### `about permissions`

<CommandUsage usage="about permissions [<qq_group_id>]" :params="['qq_group_id=QQ 群号，用于生成权限链接']" permission="public" platforms="QQBot" />

仅在 QQBot 平台可用，生成指定群聊的权限配置链接。省略群号时返回带占位提示的补全入口，群号非数字时提示格式无效。

<ChatExample
  :messages="[
    { role: 'user', text: '~about permissions 736194825' },
    { role: 'bot', key: 'core.message.about.permissions.quick_config' },
  ]"
/>

### `about ping`

<CommandUsage usage="about ping" permission="public" :aliases="['ping']" />

返回 Pong 以及运行时长、CPU、内存与磁盘占用。

<ChatExample
  :messages="[
    { role: 'user', text: '~about ping' },
    {
      role: 'bot',
      lines: [
        'Pong!',
        {
          key: 'core.message.about.ping',
          params: {
            bot_running_time: '03:12:45',
            cpu_percent: '7.4',
            ram_percent: '31.2',
            disk_percent: '48.6',
          },
        },
      ],
    },
  ]"
/>

### `about status`

<CommandUsage usage="about status" permission="superuser" :aliases="['status']" />

查看系统与运行时详情，包含进程资源占用与 WebRender 状态。

<ChatExample
  :messages="[
    { role: 'user', text: '~about status' },
    {
      role: 'bot',
      key: 'core.message.about.status.detail',
      params: {
        system_boot_time: '2026-11-01 08:03:11 (UTC+8)',
        bot_running_time: '03:12:45',
        python_version: '3.12.7',
        web_render_status: '可用',
        jobqueue_backend: 'websocket',
        client_name: 'QQ',
        command_parsed: 1248,
        parsed: 9632,
        cpu_brand: 'AMD EPYC 7763',
        cpu_percent: '7.4',
        ram: '384.2',
        ram_percent: '31.2',
        swap: '12.0',
        swap_percent: '1.5',
        disk_space: '42.6',
        disk_space_total: '100.0',
      },
    },
  ]"
/>
