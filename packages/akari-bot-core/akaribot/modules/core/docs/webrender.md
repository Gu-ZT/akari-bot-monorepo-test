---
order: 63
---

# webrender

此模块用于控制网页渲染服务。模块内全部命令均需要超级用户权限。

## 渲染服务管理

### `webrender status`

<CommandUsage usage="webrender status" permission="superuser" />

输出网页渲染服务的当前状态。

### `webrender start`

<CommandUsage usage="webrender start" permission="superuser" />

启动本地渲染服务。启动成功后重新检查渲染状态，并将结果写入运行时记录。

### `webrender stop`

<CommandUsage usage="webrender stop" permission="superuser" />

停止渲染服务，随后重新检查渲染状态，并将结果写入运行时记录。

<ChatExample
  :log="[
    '用户：~webrender stop',
    '机器人：成功。',
  ]"
/>

### `webrender reload`

<CommandUsage usage="webrender reload" permission="superuser" />

先停止再启动渲染服务，用于重新加载配置。

服务参数位于 `config/webrender.toml`（完整字段说明参见[网页渲染配置](../../../core/docs/webrender.md)）：

- **本地浏览器**：`enable` 控制开关，`browser_type` 与 `browser_executable_path` 指定浏览器类型与路径，`headless` 控制无头模式。
- **远程服务**：`remote_only` 与 `remote_web_render_url` 用于改用外部 WebRender 实例。

渲染服务不可用时，依赖截图的命令会自行处理失败结果（例如回退为文字，或直接终止且不发送图片）。
