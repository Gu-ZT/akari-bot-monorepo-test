# 文档引擎

本文介绍 AkariBot 文档引擎（实现于 `akaribot/cli/docs_engine/`），面向文档作者、主题维护者与部署运维人员。

文档引擎负责将实例中所有已安装包的 `docs/` 汇总为一个 VitePress 站点，支持构建缓存、静态预览、热更新开发预览与远程部署。

## 快速开始

在本机编写与预览文档通常仅需 3 步：

1. 执行 `akaribot docs list`，确认目标包的文档已被收录且无目录警告。
2. 执行 `akaribot docs dev`，启动热更新开发服务器实时预览改动。
3. 执行 `akaribot docs build` 与 `akaribot docs serve`，生成并核对最终静态产物。

## 前置条件与命令速查

### 工具链要求

- 环境中需要可用的 Node.js 与 `npm`，版本要求由当前主题的清单文件声明。
- 内置主题通过引擎模板内置的 `package-lock.json` 执行 `npm ci` 安装依赖。外部主题根据清单 `dependencies` 生成 `package.json` 并执行 `npm install`。
- 首次构建需要联网安装依赖，离线模式要求 `<实例根目录>/cache/docs/node_modules` 已就绪。Node.js 缺失或版本不满足要求时，命令输出工具链异常提示并退出。

### 子命令一览

<CliCommandList group="docs" />

说明：

- `list` 优先通过 core 入口读取包清单，入口不可用时回退至注册表并输出警告。CLI 自身文档始终参与汇总。
- 未指定 `--json` 时，`build`、`serve` 与 `deploy` 会实时输出阶段进度与子进程日志（在 TUI 文档页按 `l` 键可查看同一日志流）。
- 指定 `--json` 时，标准输出（stdout）仅输出结果或事件行，日志统一写入标准错误（stderr）。

### 目录发现与侧边栏结构

- 各成员包通过 `docs/config/global/docs.global.toml`（或 `.json`）声明标题、简介、分类与品牌插槽，并可用 `docs/config/docs.toml`（或 `.json`）覆盖同名键。缺少 `docs/config/` 目录时回退至旧版 `docs/doc.toml`。
- 模块文档按 `category` 在侧边栏分组，条目显示模块名称。
- 同一模块目录中的页面共享单个侧边栏条目并展示为页内标签，其中 `index.md` 对应“使用方法”，`development.md` 对应“安装与开发”，其余页面按 `order` 居中排列。
- 内置 `bundled` 主题不包含标签栏，开发页作为常规页面列出。
- 声明 `overview = false` 的包不生成包级概览页，入口直达首页，侧边栏直接列出页面。front matter 包含相同 `submenu` 的页面归入子分组。
- 侧边栏首位固定为“首页”。一级分组图标配置在 `docs.toml` 的 `[icons]` 中，分类图标配置在 `[category_icons]` 中，取值为主题注册的 Material 3 Expressive（M3E）图标名称。

## 站点配置与部署

默认配置由包内 `akaribot/cli/docs_engine/defaults.toml` 提供。

实例根目录下的 `docs.toml` 为用户覆盖层，文档引擎仅以只读方式读取该文件，未配置的键使用默认值。文件格式无效或配置表类型错误时，命令输出配置异常提示并退出。

### `docs.toml` 示例

```toml
[site]
title = "小可（AkariBot） · 文档"
lang = "zh-CN"
base = "/"
logo = ""
logo_dark = ""
avatar = ""  # 对话示例的机器人头像
character = ""
credits = ""
favicon = ""
command_prefix = ""  # 为空时使用实例核心配置的首个命令前缀
pyodide_url = ""     # 像素动画预览使用的 Pyodide 镜像基础地址，为空时使用内置镜像列表
locales = ["zh-CN"]  # 首项为默认语言，仅列一项时等同于单语言站点

[locales.zh-CN]
label = "简体中文"

[labels]
home = "首页"
overview = "概览"
usage = "使用方法"
development = "安装与开发"

[group_titles]
core = "核心"
module = "模块"

[footer]
title = "关于小可"
text = [
    "小可是由 Teahouse Studios 出品的多功能、跨平台、可自由扩展的聊天机器人助手，基于 AGPL-3.0 协议开源。",
    "请支持开发团队的工作，以便持续开发与维护。",
]

[[footer.links]]
text = "爱发电"
link = "https://afdian.com/a/teahouse"
icon = "afdian"

[[footer.links]]
text = "GitHub"
link = "https://github.com/Teahouse-Studios/akari-bot"
icon = "github"

[icons]
home = "home"
module = "widgets"

[category_icons]
"音游查询" = "music_note"

[assets]
favicon = "favicon.ico"

[build]
out_dir = "cache/docs/site"
webp = true
webp_keep_original = true

[theme]
source = "auto"
color = "#d69cdd"

[deploy]
# 由命令层解释，引擎原样传递
```

### 核心配置项说明

- **站点基础（`[site]`）**：
  - `title`、`lang` 与 `base`：分别表示站点标题、语言标签与部署基础路径。环境变量 `AKARIBOT_DOCS_BASE` 的优先级高于 `site.base`，引擎会自动将基础路径规范化为 `/.../` 形式。
  - `command_prefix`：命令前缀，同时用于 `CommandUsage` 与构建阶段展开的 `CommandInline`。为空时读取核心配置 `[config].command_prefix` 首项，无可用前缀时 `CommandInline` 回退至默认前缀 `~`。
  - `pyodide_url`：像素动画预览组件使用的 Pyodide 镜像基础地址，为空时使用内置公共镜像列表。环境变量 `AKARIBOT_DOCS_PYODIDE_URL` 的优先级高于配置文件。
  - `locales` 与 `[locales.<标签>]`：多语言清单，首项必须与 `site.lang` 一致。非默认语言读取 `docs/<标签>/`，缺失页面自动复制默认语言版本。
- **品牌插槽与页脚**：
  - 品牌插槽支持 `logo`、`logo_dark`、`avatar`、`character` 与 `credits`，依次从 `docs.toml`、首个声明 `brand = true` 的包与内置回退资源中读取，并写入 `themeConfig.akari.brand`。
  - 相对路径仅限指向实例根目录之内，构建时复制至 `public/brand-<插槽>.<ext>`，HTTP(S) 地址与以 `/` 开头的路径原样保留。
  - `[footer]` 支持 `title`、`text`、`image`（默认使用角色立绘）与 `links`（`afdian`、`github` 使用内置图标，其余值按图片路径解析）。设置 `enabled = false` 时仅保留页脚落款。
- **构建与主题（`[build]`、`[theme]`）**：
  - `out_dir` 默认为 `cache/docs/site`。`webp` 与 `webp_keep_original` 默认启用，在将位图转换为 WebP 格式的同时保留原始文件路径可用。
  - `theme.source` 可设为 `auto`、`bundled`、`file:<路径>` 或相对路径。设为 `auto` 时依次查找实例根目录与 `vendor/akari-bot-docs-template`，未找到时回退至 `bundled`。环境变量 `AKARIBOT_DOCS_THEME` 的优先级高于配置文件。
  - `theme.color` 为 `#rrggbb` 格式，写入主题默认主色。
- **文案、图标与素材**：`[labels]`、`[group_titles]`、`[icons]`、`[category_icons]` 与 `[assets]` 分别控制侧边栏文案、分组图标与内置 `favicon`。

跨包链接以目标包 `docs/` 目录下的相对路径书写，生成器会自动将其转换为站点 URL，站内绝对路径保持不变。

### 部署配置（Vercel 与 S3）

```toml
[deploy]
provider = "s3"

[deploy.vercel]
project_id = "prj_xxx"   # 与 org_id 同时指定时直接部署
org_id = "team_xxx"
project = "akaribot-docs" # 仅指定项目名称时先运行 vercel link
scope = "team-slug"

[deploy.s3]
endpoint = "https://<account>.r2.cloudflarestorage.com"
bucket = "akaribot-docs"
region = "auto"
prefix = "docs/"
public_url = "https://docs.example.com"
addressing = "auto"       # auto / path / virtual
cache_control = ""        # 为空时 HTML 使用 no-cache，assets/ 使用 immutable
```

- 密钥仅从环境变量读取（Vercel 为 `VERCEL_TOKEN`，S3 为 `AWS_ACCESS_KEY_ID`、`AWS_SECRET_ACCESS_KEY` 与可选 `AWS_SESSION_TOKEN`），保持配置文件与状态文件无敏感信息。
- 每次部署都会向 `.docs/state.json` 追加记录。`[deploy.s3]` 缺少 `bucket`、`endpoint` 或 `region` 字段时，命令会在上传前输出配置异常提示并退出。
- 仓库 GitHub Pages 工作流在临时实例 `.ci-docs` 中构建并通过 `AKARIBOT_DOCS_BASE` 注入项目前缀，要求仓库 Pages Source 设为 GitHub Actions。

## 进阶机制：产物、缓存、开发模式与主题

### 生成产物与安全边界

| 路径 | 内容 |
| --- | --- |
| `cache/docs/src` | 生成的 VitePress 源目录（每次构建前清空） |
| `cache/docs` | Node 工具链与 `node_modules` |
| `cache/docs/site` | 默认静态输出目录（可由 `build.out_dir` 覆盖） |
| `cache/docs/dev` | 开发模式源目录（同步时保留 `node_modules` 与 `.vitepress/cache`） |
| `cache/docs/.dev-staging` | 开发模式增量同步暂存目录 |
| `cache/docs/.dev.lock` | 开发模式运行锁（记录进程号、端口与基础路径） |
| `.docs/state.json` | 构建校验信息、包清单与最近 50 条部署记录 |

生成器仅允许向 `cache/docs` 目录写入文件，并校验源文件路径位于各成员包的 `docs/` 目录中，防止目录遍历。

包 key 必须匹配 `[A-Za-z0-9][A-Za-z0-9._-]*`，文件名必须匹配 `[A-Za-z0-9_.-]+.md`。

### 首页数据（`home.json`）

首页内容由 `packages/akari-bot-cli/akaribot/cli/docs_engine/home/home.json`（`schema = 1`）驱动：

- **字段**：`title`、`lead`、`sections`、`actions`、`stats`（包含 `core_version`、`total_pages`、`module_count` 与 `adapter_count`）、`roles`、`topics` 与 `contribute`。
- **链接规则**：支持 `package` + `page`、`group` 或 `url`，缺少必填字段或类型不符时中止构建。

### 构建缓存与静态预览

- **增量缓存**：校验和覆盖参与构建的包的版本、标题与文档内容，以及首页数据、公共片段（`snippets/`）、主题清单与文件、VitePress 版本和站点基础配置。
- **缓存复用与重建**：内容未变化且输出目录存在 `index.html` 时直接复用现有构建产物，指定 `--force` 时强制重新构建。更新主题后若页面未生效，可运行 `akaribot docs status` 确认实际解析的主题目录。
- **cleanUrls**：站点启用 `cleanUrls`，例如 `a.md` 映射为 `/a`，`index.md` 映射为 `/<包 key>/`。
- **静态预览**：`serve` 默认绑定本机回环地址，所有响应附带 `Cache-Control: no-store`，未匹配到静态文件时返回 `404.html`。

### 热更新开发模式（`dev`）

`dev` 监听参与构建的包的 `docs/` 目录、公共片段目录 `snippets/`、主题目录与 `docs.toml`。

变更内容先写入 `cache/docs/.dev-staging`，再按文件内容对比增量同步至 `cache/docs/dev`，避免触发 Vite 全量缓存重建。开发模式的运行规则如下：

- 文件变动在 0.6 秒防抖间隔内合并处理（可通过 `--interval` 调整）。指定 `--package` 可限定监听的包范围，其余已安装包仍参与跨包链接解析。
- 开发服务器默认使用端口 `5173`，端口被占用或传入 `--port 0` 时交由系统自动分配。运行期间会写入 `.dev.lock`，与 `clean`、`install-deps` 及 `serve` 静态预览互斥。
- 指定 `--json` 时逐行输出 `stage`、`ready`、`sync`、`warn`、`error` 与 `stopped` 事件。开发模式输出独立于正式构建，保持 `.docs/state.json` 与 `cache/docs/site` 不变。

### 主题清单与组件

外部主题通过根目录 `docs-theme.json` 声明 `name`、`version`、`theme_dir`、`vitepress`、`node`、`dependencies`、`install_mode` 与 `config`。

- **页脚插槽**：若主题提供 `composables/useAkariConfig.ts`，生成器将原入口 `index.ts` 重命名为 `theme-entry.ts`，通过新入口调用 `provideAkariComponents()` 覆盖 `Footer` 插槽，模板仓库目录保持原样。
- **主题更新**：仓库通过 `vendor/akari-bot-docs-template` 子模块（submodule）管理外部主题，克隆仓库后需要执行 `git submodule update --init --recursive`。更新主题可运行 `akaribot docs sync-theme`，依赖项变化后运行 `akaribot docs install-deps`。
- **可用组件与片段**：
  - 外部模板与内置 `bundled` 主题各自注册 `ModuleMeta`、`ModuleAlias`、`ModuleConfig`、`ModuleData`、`ModuleConfigFields`、`AdapterCapabilities`、`CliCommandOptions`、`CommandUsage`、`ChatExample`、`NoticeBox`、`ApiCatalog`、`SupportedLanguages`、`PackageDependencies` 与 `PixelPreview`。
  - 文档引擎还会为 2 套主题统一注册 `DocMetric`、`PackageCatalog`、`CliCommandList` 与 `FactList`，用于自动渲染动态计数、包目录、CLI 命令清单与源码静态枚举。`ModuleData` 与 `ModuleAlias` 在省略 `tables` 或 `names` 时由引擎在构建阶段自动补齐属性。
  - 正文行内会话命令使用 `<CommandInline command="module enable <模块名称>" />`（可通过 `prefix` 属性覆盖前缀）。文档引擎在构建阶段按 `site.command_prefix` 或核心配置 `[config].command_prefix` 首项将其展开为行内代码，无可用前缀时回退至 `~`。
  - 其中 `PackageDependencies` 按包元数据 `Requires-Dist` 过滤可选依赖组（`extra`）后自动渲染。外部模板的 `PixelPreview` 基于 `@m3e/web` 组件实现，内置 `bundled` 主题提供原始样式回退。
  - `akaribot/cli/docs_engine/snippets/` 下的公共 Markdown 片段在生成阶段复制至 `_snippets/`，页面通过 `<!-- @include: @/_snippets/<文件名>.md -->` 复用。
- **`ChatExample` 构建阶段 i18n 与扩展**：
  - 机器人回复支持在 `:messages` 与 `:buttons` 中传入 `key`、`params`、`parts`、`lines` 与 `scope`。文档引擎会在构建阶段按目标语言读取对应包的 `locales/<语言>.json` 与核心术语表生成文本，同时保留 `:log` 与纯 `{ role, text }` 用于动态结果。
  - 外部模板支持 `markdown: true`、图片预览浮层与 `{natural}` 原始尺寸、`image-width`、波浪号与带居中文字的分隔线（`〰〰〰` / `--- 文字 ---`），以及尾部图片合并气泡、`:card` 机器人卡片、嵌套按钮、`dismiss: true` 与 `:one-shot="true"`。

### 文档编写约定

- 包内文档使用简体中文，页面以一级标题开头，文件名采用小写英文与连字符。
- 图片放在 `docs/` 下随页面发布至 `/<包 key>/`，组件按相对路径引用。
- 站内链接遵循 `cleanUrls` 形式，页面正文仅描述当前行为，变更历史交由 git 记录。

## 相关文档

- [命令参考](commands.md)
- [终端界面](tui.md)
- [CLI 与 TUI 概览](index.md)
- [开发工作流](../../../../akari-bot-core/akaribot/core/docs/development-workflow.md)
