# 核心运行时

本文介绍 AkariBot 核心运行时的阅读路径、文档结构与整体定位。

`akaribot.core` 是 AkariBot 的核心运行时框架，由 `akari-bot-core` 包提供。

该包负责守护进程、消息解析、会话模型、配置、数据库、计划任务与跨进程通信，并内置 `akaribot.modules.core` 基础模块（参见[内置模块](../../modules/core/docs/index.md)）。

## 阅读指引

首次阅读核心文档时，请按当前目标选择对应的阅读顺序。

### 开发功能模块

1. 先按[模块开发](module-development.md)前半部分完成最小模块 `greet` 的生成、安装与运行。
2. 查阅[消息 API](message-api.md)了解回复消息、多轮等待交互与消息元素构造。
3. 按需补充[权限](permissions.md)、[配置](config.md)、[数据库](database.md)与[本地化](i18n.md)。

### 接入新聊天平台

1. 先阅读[适配器开发](adapter-development.md)，了解适配器包结构、能力声明与 `ContextManager` 实现。
2. 结合[架构](architecture.md)理解平台进程、Server 进程与消息收发流程。
3. 需要自定义跨进程接口或控制信号时，查阅 [JobQueue](queue.md) 与[公开 API](public-api.md)。

### 参与仓库开发或排查故障

1. 先阅读[开发流程](development-workflow.md)完成环境搭建，并了解测试与提交前检查命令。
2. 遇到启动、权限或模块无响应问题时，优先查阅[常见问题](faq.md)。
3. 排查多进程、存储或渲染问题时，再深入阅读[架构](architecture.md)、[配置](config.md)、[数据库](database.md)、[JobQueue](queue.md) 与 [WebRender](webrender.md)。

## 文档地图

核心文档按“入门开发 → 常用能力 → 底层机制 → 接口参考与故障排查”分为四组。

### 开发入门

| 页面 | 适合谁读 | 内容概要 |
| --- | --- | --- |
| [模块开发](module-development.md) | 模块开发者 | 从零创建第一个模块，以及命令、交互、正则、定时任务与 Hook 用法 |
| [适配器开发](adapter-development.md) | 适配器开发者 | 适配器包结构、平台能力声明、入口注册与 `ContextManager` 实现 |
| [开发流程](development-workflow.md) | 仓库贡献者 | 环境搭建、测试与静态检查、代码风格、分支提交与文档工具链 |

### 常用开发能力

| 页面 | 适合谁读 | 内容概要 |
| --- | --- | --- |
| [消息 API](message-api.md) | 模块开发者 | `MessageSession` 发送、等待交互、消息链与消息元素参考 |
| [权限](permissions.md) | 模块开发者、管理员 | 四层角色模型、模块与命令级权限、机器人权限与单模块授权 |
| [配置](config.md) | 模块与适配器开发者 | 配置模板声明、两层合并规则、文件布局与只读约束 |
| [数据库](database.md) | 模块开发者 | `DBModel` 定义、跨平台 Union 实体、双连接与迁移脚本 |
| [本地化](i18n.md) | 模块与适配器开发者 | `I18NContext` 用法、语言文件维护与插值规则 |
| [占位符](placeholders.md) | 模块开发者 | KE 码、I18N 标记与 AT 码的语法、解析顺序与转义规则 |

### 底层架构与设施

| 页面 | 适合谁读 | 内容概要 |
| --- | --- | --- |
| [架构](architecture.md) | 适配器开发者、维护者 | 代码结构、进程模型、消息收发流程与启动、停止生命周期 |
| [JobQueue](queue.md) | 适配器开发者、维护者 | 跨进程通信后端、节点路由、RPC 与信号机制 |
| [WebRender](webrender.md) | 部署者、模块开发者 | 本地与远程网页渲染配置、回退规则与调用接口 |

### 接口参考与故障排查

| 页面 | 适合谁读 | 内容概要 |
| --- | --- | --- |
| [公开 API](public-api.md) | 模块与适配器开发者 | `akaribot.core.api` 与 `akaribot.core.api.adapters` 分类速查 |
| [完整 API 导出清单](api-reference.md) | 所有开发者 | 由源码自动生成的完整导出签名与参数索引 |
| [常见问题](faq.md) | 部署者、开发者 | 模块无响应、权限不足、自建实例、实例更新与贡献指南 |

## 核心定位与依赖

功能模块与平台适配器均通过稳定公开接口接入核心运行时。

模块导入 `akaribot.core.api`，适配器额外导入 `akaribot.core.api.adapters`，内置模块同样遵循该分层约束。

关键约定如下：

- `akaribot`、`akaribot.modules`、`akaribot.adapters` 为 [PEP 420](https://peps.python.org/pep-0420/) 命名空间目录，不包含 `__init__.py`，`akaribot.core` 为常规包。
- `CORE_API_VERSION` 定义公开 API 版本号，运行时通过 `__api_version__` 导出。各成员包在 `manifest.toml` 的 `requires_core_api` 中声明兼容区间。
- 实例根目录由环境变量 `AKARI_INSTANCE_DIR` 指定，未设置时使用进程当前目录。配置目录可通过 `AKARI_CONFIG_PATH` 单独覆盖。

核心运行时依赖与可选依赖组（extra）如下：

| 依赖 | 用途 |
| --- | --- |
| `akari-bot-i18n` | `Locale`、文案快照与术语校验 |
| `akari-bot-webrender` | 网页与元素截图渲染 |
| `tortoise-orm` | ORM、连接管理与迁移执行 |
| `APScheduler` | 模块与核心计划任务 |
| `fastapi`、`uvicorn` | 内置 WebSocket Hub 与 HTTP 服务 |
| `httpx`、`httpx-ws` | 出站请求与 WebSocket 客户端 |

| extra | 内容 |
| --- | --- |
| `s3` | `boto3`，对象存储 |
| `mysql` | `asyncmy` 驱动 |
| `image`、`chart` | `matplotlib`，统计图表 |
| `full` | 上述三项以及品牌与表情资源包 |

多进程职责与运行细节参见[架构](architecture.md)。
