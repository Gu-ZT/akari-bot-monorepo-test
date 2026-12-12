# 文档引擎

文档引擎实现于 `akaribot/cli/docs_engine/`，负责将实例中所有已安装包的 `docs/` 汇总为一个 VitePress 站点。

它提供构建缓存、静态预览、热更新开发预览与远端部署能力。

本页面向文档作者、主题维护者与部署运维人员。

## 快速开始

本地编写与预览文档通常只需三步：

1. 执行 `akaribot docs list`，确认目标包的文档已被收录且无目录警告。
2. 执行 `akaribot docs dev`，启动热更新开发服务器实时预览改动。
3. 执行 `akaribot docs build` 与 `akaribot docs serve`，生成并核对最终静态产物。

## 前置条件与命令速查

### 工具链要求

- 环境中需要可用的 Node.js 与 `npm`，版本要求由当前主题的清单文件声明。
- 内置主题通过引擎模板自带的 `package-lock.json` 执行 `npm ci` 安装依赖。外部主题根据清单 `dependencies` 生成 `package.json` 并执行 `npm install`。
- 首次构建需联网安装依赖，离线模式要求 `<实例根目录>/cache/docs/node_modules` 已就绪。Node.js 缺失或版本不足时直接以工具链错误终止。

### 子命令一览

| 命令 | 用途 |
| --- | --- |
| `akaribot docs list` | 列出参与构建的包、分组、标题、页面数与目录降级警告 |
| `akaribot docs build` | 生成站点源码并构建，支持单包筛选、强制重建与离线构建 |
| `akaribot docs sync-theme` | 将主题模板 submodule 同步至远端最新提交（仅更新工作区） |
| `akaribot docs install-deps` | 仅安装主题所需 Node 依赖，不生成站点 |
| `akaribot docs serve` | 启动本机静态服务器预览构建产物 |
| `akaribot docs dev` | 监听文档与主题改动，差分同步至 `cache/docs/dev` 并启动开发服务器 |
| `akaribot docs deploy` | 将构建产物发布至 Vercel 或 S3 |
| `akaribot docs status` | 查看实际解析的主题、构建校验、包清单、输出目录与部署记录 |
| `akaribot docs clean` | 清空 `cache/docs` 目录 |

- `list` 优先通过 core 入口读取包清单，不可用时回退至注册表并输出警告。CLI 自身文档始终参与汇总。
- 不加 `--json` 时，`build` / `serve` / `deploy` 实时输出阶段进度与子进程日志（TUI 文档页按 `l` 查看同一日志流）。加 `--json` 时 stdout 仅输出结果或事件行，日志写入 stderr。

### 目录发现与侧边栏结构

- 各包通过 `docs/config/global/docs.global.toml`（或 `.json`）声明标题、简介、分类与品牌插槽，并可用 `docs/config/docs.toml`（或 `.json`）覆盖同名键。无 `docs/config/` 时回退至旧版 `docs/doc.toml`。
- 模块文档按 `category` 在侧边栏分组，条目显示模块名。同一模块目录内页面显示为页内标签：`index.md` 为“使用方法”，`development.md` 为“安装与开发”（不单独占侧边栏），其余页面按 `order` 居中排列。内置 `bundled` 主题无标签栏，开发页作为普通页面列出。
- 声明 `overview = false` 的包不生成包级概览页，入口直达首页，侧边栏直接列出页面。front matter 含相同 `submenu` 的页面归入二级分组。
- 侧边栏首位固定为“首页”。一级分组图标在 `docs.toml` 的 `[icons]` 配置，分类图标在 `[category_icons]` 配置，取值为主题注册的 M3E 图标名。

## 站点配置与部署

默认配置由随包分发的 `akaribot/cli/docs_engine/defaults.toml` 提供。

实例根目录 `docs.toml` 为只读覆盖层，缺失键沿用默认值。格式非法或段类型错误时会以配置错误终止。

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
command_prefix = ""  # 留空时取实例核心配置的首个命令前缀
locales = ["zh-CN"]  # 首项为默认语言；仅列一项时等同于单语言站点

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
    "请支持我们的工作以便持续开发与维护。",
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
# 由命令层解释，引擎原样透传
```

### 核心配置项说明

- **站点基础（`[site]`）**：
  - `title` / `lang` / `base`：站点标题、语言标签与部署基础路径。环境变量 `AKARIBOT_DOCS_BASE` 优先于 `site.base`，自动规范为 `/.../` 形式。
  - `command_prefix`：命令用法前缀，留空时读取核心配置 `[config].command_prefix` 首项。
  - `locales` 与 `[locales.<标签>]`：多语言清单，首项必须与 `site.lang` 一致。非默认语言读取 `docs/<标签>/`，缺失页面自动复制默认语言版本并附加 `/<标签>/` 前缀。
- **品牌插槽与页脚**：
  - `logo`、`logo_dark`、`avatar`、`character`、`credits` 按 `docs.toml` → 首个 `brand = true` 包 → 内置回退依次取值，输出至 `themeConfig.akari.brand`（同时保留 `appBar.logo` / `appBar.logoDark` / `chatAvatar` 兼容字段）。相对路径限实例根目录内并复制到 `public/brand-<插槽>.<ext>`，HTTP(S) 与 `/` 路径原样保留。
  - `footer` 写入 `themeConfig.akari.footer.about`，支持 `title`、`text`、`image`（默认用角色立绘）与 `links`（`afdian`/`github` 用内置图标，其余按图片解析）。`enabled = false` 时仅保留落款，视口窄于 840px 自动切为单栏。
- **构建与主题（`[build]`、`[theme]`）**：
  - `out_dir` 默认 `cache/docs/site`。`webp` 与 `webp_keep_original` 默认开启，转换位图同时保留原路径可用。
  - `theme.source` 支持 `auto`（依次查找实例根与仓库 `vendor/akari-bot-docs-template`，未找到回退 `bundled`）、`bundled`、`file:<路径>` 或相对路径。环境变量 `AKARIBOT_DOCS_THEME` 优先。
  - `theme.color` 为 `#rrggbb` 格式，写入 Akari 主题默认色或 `bundled` 主题的 `--vp-c-brand-*` 变量。
- **文案、图标与素材（`[labels]`、`[group_titles]`、`[icons]`、`[category_icons]`、`[assets]`）**：控制侧边栏标题、图标名及随包 `favicon` 文件名。

跨包链接以目标包 `docs/` 下的相对路径书写，生成器自动转为站点 URL，站内绝对路径保持不变。

### 部署配置（Vercel 与 S3）

```toml
[deploy]
provider = "s3"

[deploy.vercel]
project_id = "prj_xxx"   # 与 org_id 同时给出时直接部署
org_id = "team_xxx"
project = "akaribot-docs" # 仅有项目名时先执行 vercel link
scope = "team-slug"

[deploy.s3]
endpoint = "https://<account>.r2.cloudflarestorage.com"
bucket = "akaribot-docs"
region = "auto"
prefix = "docs/"
public_url = "https://docs.example.com"
addressing = "auto"       # auto / path / virtual
cache_control = ""        # 留空时 HTML 用 no-cache，assets/ 用 immutable
```

- 密钥仅从环境变量读取（Vercel 为 `VERCEL_TOKEN`，S3 为 `AWS_ACCESS_KEY_ID`、`AWS_SECRET_ACCESS_KEY` 与可选 `AWS_SESSION_TOKEN`），不写入配置文件或状态文件。
- 每次部署都会向 `.docs/state.json` 追加记录。S3 缺少 `bucket`、`endpoint` 或 `region` 时在上传前报错。
- 仓库 GitHub Pages 工作流在临时实例 `.ci-docs` 中构建并通过 `AKARIBOT_DOCS_BASE` 注入项目前缀，要求仓库 Pages Source 设为 GitHub Actions。

## 进阶机制：产物、缓存、开发模式与主题

### 生成产物与安全边界

| 路径 | 内容 |
| --- | --- |
| `cache/docs/src` | 生成的 VitePress 源目录（每次构建前清空） |
| `cache/docs` | Node 工具链与 `node_modules` |
| `cache/docs/site` | 默认静态输出目录（可由 `build.out_dir` 覆盖） |
| `cache/docs/dev` | 开发模式源目录（同步时保留 `node_modules` 与 `.vitepress/cache`） |
| `cache/docs/.dev-staging` | 开发模式差分同步暂存目录 |
| `cache/docs/.dev.lock` | 开发模式运行锁（记录进程、端口与基路径） |
| `.docs/state.json` | 构建指纹、包清单与最近 50 条部署记录 |

生成器仅允许写入 `cache/docs` 目录内，并校验路径位于各包 `docs/` 内以防止目录遍历。

包 key 必须匹配 `[A-Za-z0-9][A-Za-z0-9._-]*`，文件名必须匹配 `[A-Za-z0-9_.-]+.md`。

### 首页数据（`home.json`）

首页内容由 `packages/akari-bot-cli/akaribot/cli/docs_engine/home/home.json`（`schema = 1`）驱动：

- **字段**：`title`/`lead`、`sections`、`actions`、`stats`（`core_version`/`total_pages`/`module_count`/`adapter_count`）、`roles`、`topics` 与 `contribute`。
- **链接规则**：支持 `package` + `page`、`group` 或 `url`，缺少必填字段或类型不符时中止构建。

### 构建缓存与静态预览

- **增量缓存**：校验和覆盖参与包版本/标题/文档内容、主题清单与文件、VitePress 版本与站点基础配置。未变化且存在 `index.html` 时直接复用产物，`--force` 强制重建。主题更新后若未生效，可用 `docs status` 确认实际解析的主题目录。
- **cleanUrls 与预览**：站点启用 `cleanUrls`（`a.md` → `/a`，`index.md` → `/<包 key>/`）。`serve` 默认绑定回环地址，所有响应附带 `Cache-Control: no-store`，未命中文件交由 `404.html`。

### 热更新开发模式（`dev`）

`dev` 监听参与包的 `docs/`、主题目录与 `docs.toml`。变更先写入 `cache/docs/.dev-staging`，再按内容差分同步至 `cache/docs/dev`，避免 Vite 全量失效：

- 变动在 0.6 秒静默窗口内合并（`--interval` 可调），`--package` 可限定监听范围，其余包仍参与链接解析。
- 默认端口 `5173`，被占用或 `--port 0` 时改由系统分配。运行期间写入 `.dev.lock`，与 `clean`、`install-deps` 互斥，且与静态预览不能同时运行。
- `--json` 逐行输出 `stage`、`ready`、`sync`、`warn`、`error`、`stopped` 事件。开发模式不改动 `.docs/state.json` 与 `cache/docs/site`。

### 主题清单与组件

外部主题通过根目录 `docs-theme.json` 声明 `name`/`version`、`theme_dir`、`vitepress`、`node`、`dependencies`、`install_mode` 与 `config`。

- **页脚插槽**：若主题提供 `composables/useAkariConfig.ts`，生成器将原入口 `index.ts` 重命名为 `theme-entry.ts`，通过新入口调用 `provideAkariComponents()` 覆盖 `Footer` 插槽，不修改模板仓库本身。
- **主题更新**：仓库使用 `vendor/akari-bot-docs-template` submodule（克隆后执行 `git submodule update --init --recursive`），更新用 `akaribot docs sync-theme`，依赖变化后执行 `akaribot docs install-deps`。
- **可用组件**：外部模板提供 `ModuleMeta`、`ModuleAlias`、`ModuleConfig`、`ModuleData`、`CommandUsage`、`ChatExample`、`NoticeBox` 与 `PackageDependencies`（按包元数据 `Requires-Dist` 过滤 `extra` 自动渲染）。内置 `bundled` 主题提供 `ModuleMeta`、`NoticeBox`、`CommandUsage`、`ChatExample` 与 `PackageDependencies` 的基础实现。
- **外部模板 `ChatExample` 扩展**：支持 `markdown: true`、图片预览浮层与 `{natural}` 原始尺寸、`image-width`、三个以上波浪号时间分隔线、尾部图片合并气泡、`:card` 机器人卡片、二级按钮、`dismiss: true` 与 `:one-shot="true"`。

### 文档编写约定

- 包内文档使用简体中文，页面以一级标题开头，文件名采用小写英文与连字符。
- 图片放在 `docs/` 下随页面发布至 `/<包 key>/`，组件按相对路径引用。
- 站内链接遵循 `cleanUrls` 形式，页面正文仅描述当前行为，变更历史交由 git 记录。

## 相关文档

- [命令参考](commands.md)
- [终端界面](tui.md)
- [CLI 与 TUI 概览](index.md)
- [开发工作流](../../../../akari-bot-core/akaribot/core/docs/development-workflow.md)
