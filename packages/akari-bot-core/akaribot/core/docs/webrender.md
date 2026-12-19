# WebRender

本文介绍 WebRender 的运行模式选型、配置方式、模块调用接口以及回退与运维方法。

WebRender 通过 `akari-bot-webrender` 客户端将 HTML、网页或页面元素渲染为图片，常用于帮助菜单、Wiki 信息框、图片表格与网页截图。

## 运行模式选型

部署前可按宿主机环境直接选择模式：

- **无需图片渲染**：保持默认 `enable=false`，帮助菜单等模块自动输出纯文本或表格。
- **本机可运行浏览器**：设置 `enable=true` 且 `remote_only=false`，由本机 Playwright 浏览器渲染。
- **本机资源受限**：部署独立的远程渲染服务，配置 `remote_web_render_url` 并启用 `remote_only=true`。

完整组合行为如下：

| 配置组合 | 实际行为 |
| --- | --- |
| `enable=false` | 跳过浏览器初始化，状态检查返回不可用 |
| `enable=true`、`remote_only=false`、URL 为空 | 仅使用本机 Playwright 浏览器 |
| `enable=true`、`remote_only=false`、URL 非空 | 优先使用本机浏览器，本机不可用或渲染失败时回退至远程服务 |
| `enable=true`、`remote_only=true`、URL 非空 | 跳过本机浏览器，全部请求（包含状态查询）转发至远程服务 |
| `enable=true`、`remote_only=true`、URL 为空 | 未配置远程服务，渲染不可用 |

## 配置与启用

<ModuleConfig table="webrender" />

<ModuleConfigFields table="webrender" />

以下示例展示如何通过 CLI 修改配置：

```sh
akaribot config schema --table webrender
akaribot config set enable true --table webrender
akaribot config set browser_type firefox --table webrender
```

修改配置后需要重启实例才能生效，<CommandInline command="webrender reload" /> 仅重启浏览器实例。

远程渲染服务的部署方式参见独立项目 [`akari-bot-webrender`](https://github.com/Teahouse-Studios/akari-bot-webrender)。

## 在模块中调用

模块通过 `akaribot.core.api` 导入 `web_render` 单例与选项类，调用前建议先检查服务状态。

示例：

```python
from akaribot.core.api import (
    ElementScreenshotOptions,
    check_web_render_status,
    web_render,
)

if await check_web_render_status():
    images = await web_render.element_screenshot(
        ElementScreenshotOptions(content=html, element=[".card"])
    )
```

常用方法：

- `web_render.element_screenshot(ElementScreenshotOptions(...))`：截取 HTML 中匹配选择器的元素。
- `web_render.page_screenshot(PageScreenshotOptions(...))`：截取整张网页。
- `web_render.section_screenshot(SectionScreenshotOptions(...))`：截取页面指定区域。
- `web_render.source(SourceOptions(...))`：获取渲染后的页面源码或文本。
- `web_render.get_raw(RawOptions(...))`：发送原始请求并返回响应内容。

## 文本回退与远程回退

`await check_web_render_status()` 返回 `False` 时，调用方无需发起截图请求。

帮助菜单在渲染前检查 `Bot.Info.web_render_status`，服务不可用时自动展示为文字或表格。未预先检查的模块在调用失败返回 `None` 后同样转为纯文本输出。

<NoticeBox type="info" title="远程回退">

配置 `remote_web_render_url` 后，本机渲染失败时自动改用远程服务：

- 本机浏览器未初始化、渲染结果为空或发生异常时，均判定为本机渲染失败。
- 远程服务也执行失败时，客户端返回空结果。
- 设置 `remote_only=true` 时跳过本机浏览器，此时远程地址必须有效且可访问。

</NoticeBox>

## 运维命令与生命周期

Server 启动时在后台任务中调用 `init_web_render()`，并将 `check_web_render_status()` 的结果写入 `Bot.Info.web_render_status`。

初始化失败时，系统仅记录日志并将服务状态标记为不可用。进程退出时由 `close_web_render()` 关闭本机浏览器。

内置基础模块 `webrender` 提供以下超级用户管理命令：

| 命令 | 说明 |
| --- | --- |
| <CommandInline command="webrender status" /> | 查看渲染服务状态 |
| <CommandInline command="webrender start" /> | 按当前配置初始化（`remote_only` 模式下仅检查远程状态） |
| <CommandInline command="webrender stop" /> | 关闭本机浏览器（`remote_only` 模式下仅更新状态标志） |
| <CommandInline command="webrender reload" /> | 先关闭再重新初始化 |

## 相关文档

- <CommandInline command="webrender" /> 命令的权限与示例，参见[内置工具](../../modules/core/docs/webrender.md)。
- `web_render` 与图像辅助接口的完整导出，参见[公开 API](public-api.md)。
- 配置分层与修改方式，参见[配置](config.md)。
