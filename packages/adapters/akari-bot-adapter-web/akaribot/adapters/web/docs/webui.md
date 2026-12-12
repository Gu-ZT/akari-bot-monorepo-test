# WebUI 控制台

Web 适配器在实例内启动 FastAPI 与 uvicorn 服务，提供控制台和内置 API。控制台通过会话连接机器人，支持发送消息、管理配置、查阅日志与统计数据。

适配器默认启用，使用实例内服务，不需要平台账号。

## 启用与安装

在实例目录内执行以下命令：

```sh
akaribot module add akari-bot-adapter-web
```

也可以在 `akaribot init` 时附加 `--adapter web` 参数。`bot_web.enable` 默认为 `true`，安装后随实例启动。

前端静态资源优先从实例的 `data/webui/dist` 读取，该目录不存在时使用 `akari-bot-webui` 包。

## 访问地址

服务默认监听 `127.0.0.1:6485`，控制台地址为 `http://127.0.0.1:6485/webui`。服务启动时会将实际地址写入日志。`web_host` 为 `0.0.0.0` 时，服务还会列出本机网络地址。

`web_port` 被占用时，服务从该端口开始，在 `127.0.0.1` 上依次尝试后面的端口，最多 100 个。无可用端口时，服务记录 `API port is disabled.` 并结束 Web 适配器进程。

`web_port = 0` 表示禁用服务。服务切换至其他端口后，应以日志中的实际端口访问。

`enable_https = true` 仅将日志与 `/api/init` 返回的访问协议设置为 `https`。TLS 由反向代理终止。

## 配置

配置表为 `bot_web`，密钥表为 `bot_web_secret`。两张表均位于 `config/bot_web.toml`。

服务启动时读取 `web_host`、`web_port`、`enable`、`enable_https`、`allow_origins`、`forwarded_allow_ips` 与 `login_max_attempt`。修改上述字段后需要重启实例。

| 字段 | 表 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `enable` | `bot_web` | `true` | 是否启动 Web 服务。 |
| `enable_https` | `bot_web` | `false` | 访问地址是否使用 HTTPS。 |
| `web_host` | `bot_web` | `127.0.0.1` | 监听地址，`0.0.0.0` 表示所有地址。 |
| `web_port` | `bot_web` | `6485` | 监听端口，`0` 表示禁用。 |
| `login_max_attempt` | `bot_web` | `5` | 10 分钟内允许的登录失败次数。 |
| `heartbeat_attempt` | `bot_web` | `3` | 心跳消息尝试次数。 |
| `heartbeat_interval` | `bot_web` | `30` | 心跳间隔，单位为秒。 |
| `heartbeat_timeout` | `bot_web` | `5` | 心跳回应超时，单位为秒。 |
| `allow_origins` | `bot_web_secret` | `[]` | 允许的 CORS 来源列表。 |
| `forwarded_allow_ips` | `bot_web_secret` | `["127.0.0.1"]` | 可信反向代理地址列表。 |
| `jwt_secret` | `bot_web_secret` | `""` | 内置 API 的 JWT 签名密钥。 |

`jwt_secret` 为空时，Web 服务首次启动会生成 32 字节随机值并写回 `bot_web_secret`。修改该值会使已经发出的令牌全部失效。

## 登录与密码

未设置密码时，`POST /api/login` 无需口令，直接签发令牌。首次登录后应立即在控制台设置高强度密码。将服务暴露至公网前必须先设置密码。

密码以 Argon2 哈希保存在 `data/private/web/.password`。删除该文件即可重置密码，两步验证与恢复代码将一并失效。后续可重新执行免密登录并配置新密码。运行中的服务每 30 秒检查一次文件，发现被删除时记录安全事件。

<NoticeBox type="danger">

删除密码文件等同于将控制台恢复为无密码状态。删除前先停止实例或限制端口访问，设置新密码后再恢复实例与端口访问。

</NoticeBox>

服务按来源 IP 统计 10 分钟内的登录失败次数，超过 `login_max_attempt` 后封禁该 IP 1 小时。同一窗口内失败达到 3 次后，响应延迟逐次增加，最多 5 秒。登录与令牌校验接口另有每分钟 10 次的限流。

令牌有效期 24 小时。修改密码会更新密码文件的 `last_updated`，此前发出的令牌随即失效。

控制台支持基于时间的一次性密码（TOTP）两步验证，启用时会生成 8 个一次性恢复代码。启用两步验证后不能通过 API 清除密码，需要先停用两步验证。

## 反向代理与 HTTPS

- `forwarded_allow_ips` 会传递给 uvicorn。仅来自上述地址的 `X-Forwarded-For` 会被采信，默认仅信任本机。代理不在本机时，填入代理地址。`["*"]` 信任所有来源，不建议在不可控网络中使用。
- `allow_origins` 控制浏览器跨域访问。留空表示不向其他来源开放跨源资源共享（CORS）。前后端分离部署时，填入控制台的实际来源，`["*"]` 表示信任所有来源。
- 在反向代理上终止 TLS，再将请求转发至 `127.0.0.1:6485`。同时将 `enable_https` 设为 `true`，使日志与前端获取正确的访问协议。
- 直接对外监听时，需要在防火墙中放行公网端口，并先设置密码。

## 功能范围

控制台与内置 API 目前提供以下功能：

- 面板与运行信息：系统、进程、内存、磁盘、机器人版本与消息统计（`/api/server-info`）。
- 统计：消息量与按模块汇总的调用次数（`/api/analytics`、`/api/analytics/modules`）。
- 配置：列出、读取、写入与删除 `config/` 下的 TOML 文件。`config.toml` 受保护，不能通过接口删除。
- 日志：通过 `/ws/logs` 推送当天 `logs/*_<日期>.log` 的新增内容。
- 聊天：通过 `/ws/chat` 发送文本与图片、添加表情回应，并处理按钮回调与心跳。
- 会话与用户：查询和修改场景、用户数据，调整屏蔽、禁止发言、信任、超级管理员与模块启用状态。
- 模块：模块列表、说明文档、关联模块，以及重载、加载与卸载。
- 包管理：列出已安装与可安装的模块包和适配器包，查看模块的全局加载状态，并支持通过 `/api/packages/*` 安装、卸载与更新包。
  - 写入操作交由 `akaribot module` 命令执行，进度以事件流返回。
  - 卸载支持保留数据、清理数据与级联卸载三种方式。
- 适配器：通过 `/api/adapters/*` 列出适配器实例、新增或移除实例、切换 `enable` 并写入单项配置。写入操作交由 `akaribot adapter` 与 `akaribot config` 执行，修改后需要重启实例。
- 命令定位：按 `AKARIBOT_CLI_PATH`、当前 Python 解释器所在目录、`PATH` 的顺序查找 `akaribot`，未找到时返回 503。同一时刻仅允许执行一条写入操作，并发请求返回 409。
- 文件：浏览与编辑实例的 `assets/`、`data/`、`cache/` 及模块的 `assets/` 与 `data/`，支持上传、新建、重命名、下载与删除。媒体文件通过 `/api/media/{token}` 读取。
- WebRender：查看状态，启动或停止服务，并执行测试渲染。
- 更新与重启：`/api/update` 与 `/api/restart`。

设置环境变量 `DEV_MODE=true` 后，会额外开放 `/api/dev/database/*` 的数据库模型浏览与 SQL 执行，以及 `/api/dev/files/*` 的开发文件接口。
