# 品牌资源

本文介绍品牌资源包的内容、安装方式、文档站点插槽与维护要求。

`akari-bot-assets-brand` 提供 AkariBot 的角色立绘、像素动画、标志与制作人员名单。立绘与标志由画师提供，请保留原件。

## 内容物

| 文件 | 用途 |
| --- | --- |
| `character_marked.png` | 角色立绘，用于 `~about` 等展示场景 |
| `character_dress_detail.png` | 角色服装正面参考图 |
| `pixel/` | 小可的正面像素图、静态一览图、渲染脚本与预览工具 |
| `akaribot_logo.png` | 日间标志，用于邮件报告、界面配图与文档站点 |
| `akaribot_logo_dark.png` | 夜间标志，用于深色模式的文档站点 |
| `akaribot_avatar.jpg` | 机器人头像，用于文档站点的命令对话示例 |
| `credits.txt` | 制作人员名单，包含主开发者、功能协助、画师与标志设计 |
| `LICENSE` | 品牌资产许可证 |
| `manifest.toml` | 包说明清单，声明清单结构版本与兼容的 core API 版本范围 |

## 安装与定位

```sh
uv pip install akari-bot-assets-brand
```

`akari-bot-core[full]` 已包含本包。`akaribot init` 默认安装该可选依赖组（extra）。指定 `--minimal` 时不安装本包。

包内仅导出一个函数：

```python
from akaribot.assets.brand import brand_dir

path = brand_dir() / "character_marked.png"
```

`brand_dir()` 返回本包资源的根目录。core 的 `find_brand_asset(name)` 按先资源包、后实例 `assets/` 目录的顺序查找，均缺失时返回 `None`。

调用方会对缺失资源执行自动回退处理。例如 `~about` 缺少图片时仍正常回复文字，SMTP 报告缺少标志时也正常发送。

## 像素人物

请通过 `brand_dir() / "pixel"` 定位像素人物资源。正面图的文件名为 `akari_25.png`、`akari_50.png` 和 `akari_100.png`，数字表示画布边长，单位为像素。

`pixel/review/` 中包含八向对照、47 种表情、大动作关键帧、相邻尺寸与终端配色五张静态一览图。正面待机时，除 `smile` 外的表情均配有手臂姿态，并结合缩放、倾角、歪头与挤压拉伸呈现动态表现。

大动作共包含二十九组场景：

- 入场与退场演出：进入魔镜、跃出魔镜、魔书传送降临、花瓣化形登场、发条齿轮显现、洋伞花雨荡入、泡泡飘落入场、跃入魔书退场与水珠消散退场。
- 情景演出：浇花、紫藤秋千、魔书传送、喝茶、花瓣应援、记忆沙漏、翻找菱形小包、鼻尖停蝴蝶、发条上弦重启、魔书折纸飞机、魔书叠叠乐、魔镜恶作剧、虚空垂钓、召唤布丁塔、侦探放大镜、八音盒人偶、星愿折纸灯、花环停彩蝶、蒲公英许愿与白布小幽灵。

`pixel/review/` 支持静态托管，浏览器可通过 Pyodide 与 Pillow 实时渲染，并导出动态 PNG（APNG）或图形交换格式（GIF）。你可以在站点内直接打开[像素动画预览](pixel-preview.md)查看，或在安装 Pillow 后运行 `pixel/preview.py` 实时预览。静态导出命令与终端播放示例参见 `pixel/README.md`。

### TUI 装饰插槽

本包在 `pyproject.toml` 的 `[project.entry-points."akaribot.tui.slots"]` 中声明 `mascot` 入口，指向 `akaribot.assets.brand.tui_slot:create_mascot_slot`。元数据与动作响应配置保存在同目录的 `tui_slot.toml` 中。

TUI 通过该入口发现小可像素形象提供者，用于呈现入场演出、待机动画、点击互动与页面状态反应。

入场演出在跃出魔镜、墙后探头、魔书传送降临、花瓣化形登场、发条齿轮显现、洋伞花雨荡入与泡泡飘落入场之间随机选择。

画布边长的取值范围为 25 到 100 像素，默认尺寸为 28 像素。

像素渲染依赖可选安装的 Pillow。运行环境未安装 Pillow 时，`create_mascot_slot()` 返回 `None`，TUI 自动隐藏该装饰区域。

## 文档站点的品牌插槽

文档引擎将品牌资源拆分为五个插槽。插槽可由品牌包提供，也可以由实例配置覆盖。

| 插槽 | 用途 | 未提供时 |
| --- | --- | --- |
| `logo` | 日间标志，用于顶栏、侧边栏、页脚与首页 | 使用内置的日间标志 |
| `logo_dark` | 夜间标志，用于深色模式的同一组位置 | 使用内置的夜间标志 |
| `avatar` | 命令对话示例的机器人头像 | 使用内置的日间标志 |
| `character` | 角色立绘 | 使用内置的占位图 |
| `credits` | 制作人员文本 | 留空 |

### 由品牌包提供

品牌包在包内 `docs/config/global/docs.global.toml` 中声明 `brand = true`、五个品牌插槽字段以及可选的像素预览运行时字段。字段值为相对包根目录的文件路径。

```toml
brand = true

logo = "akaribot_logo.png"
logo_dark = "akaribot_logo_dark.png"
avatar = "akaribot_avatar.jpg"
character = "character_marked.png"
credits = "credits.txt"
pixel_runtime = "pixel/review/pixel_runtime.zip"
pixel_worker = "pixel/review/pyodide-worker.js"
```

当 `pixel_runtime` 与 `pixel_worker` 均有效时，文档引擎会将对应文件发布至站点 `public/pixel-preview/`，并将访问路径写入 `themeConfig.akari.pixelPreview`。外部主题与内置默认主题中的 `<PixelPreview />` 组件均可读取该配置。

文档引擎在已安装的文档包中寻找首个 `brand = true` 的提供者。路径必须位于包目录内，指向包目录之外的路径会被拒绝并发出警告。

旧包未声明 `brand` 字段时，引擎仍兼容首个声明 `logo` 或 `avatar` 的包。明确声明 `brand = true` 的包始终优先。

### 由实例覆盖

实例可在 `docs.toml` 的 `[site]` 中逐项覆盖插槽。相对路径按实例根目录解析。

```toml
[site]
logo = "assets/logo.png"
logo_dark = "assets/logo-dark.png"
avatar = "assets/avatar.jpg"
character = "assets/character.png"
credits = "assets/credits.txt"
```

覆盖顺序固定为：

1. `docs.toml` 的 `[site]` 字段
2. 品牌包声明的字段
3. 内置资源

任意一层缺失时继续向后查找。品牌包未安装，或安装后未声明特定字段，均不会导致构建失败。

### 主题接口

生成器将最终结果写入 `themeConfig.akari.brand`。自定义主题与页面组件可直接读取该对象。

```json
{
  "akari": {
    "brand": {
      "logo": "/brand-logo.png",
      "logoDark": "/brand-logo-dark.png",
      "avatar": "/brand-avatar.jpg",
      "character": "/brand-character.png",
      "credits": "/brand-credits.txt"
    }
  }
}
```

内置顶栏、侧边栏、页脚与首页通过 `useBrandAsset()` 读取插槽，外部组件直接读取 `themeConfig.akari.brand` 即可。

兼容字段 `akari.appBar.logo`、`akari.appBar.logoDark` 与 `akari.chatAvatar` 分别映射自 `logo`、`logoDark` 与 `avatar`。

深色模式是否生效由主题的明暗状态确定。首页、顶栏、侧边栏与页脚会在切换明暗时重新选择 `logo` 或 `logoDark`，主题选取颜色也会重新采样当前标志。

### 内置回退

未安装品牌包时，生成器将 CLI 内置默认资源复制至站点：

| 插槽 | 回退文件 |
| --- | --- |
| `logo` | `/brand-logo.png` |
| `logo_dark` | `/brand-logo-dark.png` |
| `avatar` | `/brand-avatar.png` |
| `character` | `/brand-character.png` |
| `credits` | 空字符串 |

回退不依赖 `akari-bot-assets-brand`，文档站点仍能正常显示。需要品牌立绘或完整制作人员名单时再安装品牌包。

## 许可证

立绘由 OasisAkari 提供，标志由 SAWARATSUKI 提供，二者保留全部权利，许可证保存在同目录下的 `LICENSE` 文件中。

本包许可证与本仓库主体的 AGPL-3.0 协议不同。分发时必须原样携带 `LICENSE`，不得套用仓库根目录许可证，也不得将资产单独重新分发。

## 不得重新编码

立绘与标志必须保持画师交付的原件：

- 不得为压缩体积而重新压缩、降采样或转换格式。降采样或转换调色板会导致画面明显模糊。
- 需要控制体积或显示尺寸时，请在使用方调整展示宽度或缩放比例。
- 包内测试会核对资产与许可证是否齐全、立绘是否保持原件规格、标志是否可解码且非空。替换文件前请先确认满足这些要求。

新增品牌资产时，将原件放入本目录，并在 `LICENSE` 或 `credits.txt` 中补充来源与授权说明。
