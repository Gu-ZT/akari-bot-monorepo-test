# Web 控制台适配器

Web 控制台适配器在实例内启动 Web 服务，提供 WebUI 控制台与内置 API。

## 平台概述

服务基于 FastAPI 与 uvicorn。前端静态资源优先读取实例的 `data/webui/dist` 目录，该目录不存在时使用 `akari-bot-webui` 包。

控制台通过会话连接机器人，支持发送消息、管理会话与文件，也可以查阅配置、日志与统计数据。

适配器默认启用，使用实例内服务，无需平台账号。访问、认证与反向代理的完整说明参见 [WebUI 控制台](webui.md)。

## 安装

在实例目录中执行以下命令：

```sh
akaribot module add akari-bot-adapter-web
```

适配器的 `enable` 默认为 `true`，安装后随守护进程启动。

## 配置

<ModuleConfig table="bot_web" secret instance="web" />

完整配置字段与默认值参见[配置项](config.md)。

## 监听地址与端口

- 默认监听 `127.0.0.1:6485`，WebUI 地址为 `http://127.0.0.1:6485/webui`。
- 端口被占用时，服务从 `web_port` 开始向后逐个尝试，最多尝试 100 个端口。无可用端口时进程退出。
- 将 `web_port` 设为 `0` 时禁用服务。
- 将 `enable_https` 设为 `true` 仅使日志与 `/api/init` 返回的访问协议变为 `https`，HTTPS/TLS 加密仍由反向代理处理。

## 认证

- 未设置密码时，登录接口直接返回令牌。初次访问后应立即设置密码。
- 认证支持 Argon2 密码哈希、基于时间的一次性密码（TOTP）两步验证与恢复代码。
- 令牌有效期为 24 小时。修改密码后旧令牌失效。
- `login_max_attempt` 控制 10 分钟内的登录失败次数上限。超过上限后，服务会将来源 IP 封禁 1 小时。
- `jwt_secret` 为空时，适配器在首次启动期间会自动生成密钥并写回配置文件。
- `allow_origins` 控制跨源资源共享（CORS）来源。`forwarded_allow_ips` 指定可信反向代理地址。

## 包与适配器管理

内置 API 提供模块包、适配器包与适配器实例的管理接口，覆盖 `akaribot module`、`akaribot adapter` 与 `akaribot config set` 的主要功能。接口范围参见 [WebUI 控制台](webui.md)。

接口的主要行为如下：

- 读取接口返回 `akaribot` 命令的 `--json` 输出。
- 写入接口交由 `akaribot` 子进程执行。
- 安装、卸载与更新以事件流返回进度。
- 适配器的 `enable` 与配置项修改后，需要重启实例才能生效。

## 平台能力

<AdapterCapabilities adapter="web" />

补充说明：

- 出站支持发送图片、音频与视频，入站支持文本与图片。
- 你可以在控制台界面中切换是否渲染 Markdown。
- 控制台始终可用，无需按会话启用模块。

## 私聊与群聊

- 目标固定为 `Web|Console|0`，发送者固定为 `Web|0`，会话按私聊处理。
- `Web|0` 在服务启动时自动获得超级用户身份。
- 所有控制台消息进入同一会话。

## 外部依赖

- `akari-bot-webui` 提供 WebUI 静态资源。实例中存在 `data/webui/dist` 时优先使用该目录。
- uvicorn 提供 HTTP 服务。公网部署时由反向代理处理 HTTPS/TLS 加密。
