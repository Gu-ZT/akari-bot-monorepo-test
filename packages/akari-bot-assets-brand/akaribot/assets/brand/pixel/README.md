# 小可像素人物

本文介绍小可像素图的预览、生成与播放方式，涵盖网页、Python 和终端界面（TUI）。

正面图有 [100 × 100](akari_100.png)、[50 × 50](akari_50.png) 和 [25 × 25](akari_25.png) 三种尺寸。[尺寸对照图](preview.png) 展示每张图的放大效果和原始大小。资源授权参见[品牌资源许可证](../LICENSE)。

## 预览

直接打开[离线预览](review/index.html)可查看全部尺寸的静帧，以及 25、32、50 和 100 像素的预制动画。复制预览页时请保留整个 `review/` 目录。

动态预览需要 Python 和 Pillow。Python 的版本要求参见品牌资源包的 `pyproject.toml`。

请在仓库根目录运行以下命令，然后打开[动态预览](http://127.0.0.1:8765/)。预览服务仅监听本机地址。若要停止服务，请在终端按 `Ctrl+C`。

```sh
actor=packages/akari-bot-assets-brand/akaribot/assets/brand/pixel
.venv/bin/python -B "$actor/preview.py"
```

拖动“画布边长”滑块可逐像素调整尺寸，取值范围为 25 到 100 像素。调整尺寸时，预览器保留播放进度和暂停状态。

- 选择“自动放大”时，预览器按站立身高对齐主画面和八向造型，保持脚底线位置固定。
- 选择“原尺寸”或固定倍数可检查实际像素。点击“导出动画”可将当前组合保存为动态 PNG（APNG）文件。
- 点击“随机动作”后，预览服务按当前播放时间绘制主画面和 25、50、100 像素对照图。

每组的 19 个动作各出现一次，15 种表情各出现一到两次。勾选“连续换组”后，每轮的 15 组动作涵盖全部 285 种动作与表情组合。

取消勾选“连续换组”后，预览器会循环播放当前组。点击分段按钮可跳转至对应动作。

输入之前记录的种子可复现对应的动作组。点击“重播”可从头播放当前组。

### 动作与尺寸对照

在“动作回放”中选择“右走接跳”，勾选“脚底线”。暂停后，点击两侧的箭头可逐帧查看，每步 40 ms。起跳、最高点和落地分别对应 760、960 和 1160 ms。

请在“逐像素检查”中选择“步长 2 px”。点击箭头可在相邻的两个奇数边长或两个偶数边长之间切换。点击下方的八向造型可切换视角。

| 预览 | 检查内容 |
| --- | --- |
| [八向对照](review/directions.png)与[表情对照](review/expressions.png) | 八个朝向的遮挡关系与 15 种表情的眼位、嘴形 |
| [相邻尺寸](review/adjacent.png)与[缩放往返](review/zoom.apng) | 轮廓、眼距与配饰在相邻尺寸下的变化 |
| [动作回放](review/showcase.gif)与[大动作对照](review/stories.gif) | 转身、行走、蹦跳、浇花、进出魔镜和荡秋千 |
| [翻书](review/100/read.apng)与[墙后探头](review/100/peek.apng) | 翻页时的纸边与侧倾时双手的位置 |
| [进入魔镜](review/100/mirror_in.apng)与[跃出魔镜](review/100/mirror_out.apng) | 镜框的消失与出现、起跳高度和落地姿势 |
| [终端配色](review/terminal.png) | 深浅背景下的真彩色和 256 色效果 |

## 生成与验证

请在仓库根目录执行以下命令。`build.py` 将静帧、动画、图集与播放清单写入 `review/`。三张正面图与 `preview.png` 由 `draw.py` 单独生成。

```sh
actor=packages/akari-bot-assets-brand/akaribot/assets/brand/pixel
.venv/bin/python -B "$actor/build.py"
.venv/bin/python -B "$actor/verify.py" --all-sizes
```

运行 `build.py --size 37` 可单独生成 `review/37/` 下的图集、索引帧、清单与 APNG。

`verify.py` 核对八向静帧、三张正面图与缩放结果，检查动作事件、循环接缝和支撑脚的位置。脚本还会验证四组预制片段、动态关键帧和随机配对的覆盖范围。

指定 `--all-sizes` 时，脚本还会在每个尺寸下检查全部动作、各方向的表情与紧凑跳跃。逐帧检查包括躯干与袖口处的空隙、轮廓外的孤立像素、人物尺寸及肩到手的距离。

## 渲染与扩展

`pixel_actor/layout.py` 以 25、50 和 100 像素为基准，在相邻基准之间计算眼位、下巴、腰线和裙摆的位置。

正面对称轴的横坐标为 `(size - 1) / 2`。画布边长为奇数时，对称轴穿过中央像素。边长为偶数时，对称轴位于中间两列之间。

角色的绘制代码位于 `characters/akari/`。扩展角色时，请按以下分工选择文件。

| 文件 | 用途 |
| --- | --- |
| `front.py`、`views.py`、`costume.py` | 正面图层、侧面与背面造型、服装和步态 |
| `features.py` | 表情参数、五官与眼部图案 |
| `gestures.py`、`stories.py` | 手势、道具、魔镜和秋千等场景 |
| `scenes.py` | 动作时长、带时间戳的指令、片段入口与出口 |

### 实时渲染

以下 Python 示例均从 `pixel/` 目录运行。时间以毫秒为单位，指令从最近一次调用 `advance_to()` 的时刻生效。多次渲染同一姿势可保持不同尺寸的动作进度一致。

```python
from characters.akari import akari
from pixel_actor.motion import Animator
from pixel_actor.render import Renderer

actor = Animator(akari, seed=7)
renderer = Renderer(akari)
actor.move("right")
actor.advance_to(800)
actor.stop()
actor.jump()
actor.express("happy", duration_ms=900)
pose, events = actor.advance_to(1400)
frames = [renderer.render(pose, size) for size in (25, 37, 38, 50, 75, 100)]
```

- 调用 `turn("back")` 可转向背面。调用 `move("left")` 或 `move("right")` 可向左或向右行走。调用 `stop()` 可收步并回正。
- 跳跃期间可更新方向，小可落地后按最近一次输入转身。
- 调用 `express("wink", side="left")` 时，小可眨左眼。创建 `Animator` 时指定 `automatic=False` 可停用随机眨眼。调用 `blink()` 可触发一次眨眼。

正面站立时可调用 `gesture("read", 3120)` 翻书，或调用 `gesture("peek", 3280)` 从墙后探头。调用 `gesture("water", 4720)` 可浇花。调用 `gesture("swing", 4720)` 可荡秋千。

手势可以搭配 `express()` 指定的表情。要按预览器的时间点自动切换表情和眨眼，可使用 `characters.akari.scenes` 中对应的 `SCENES` 片段。

`SCENES["mirror_in"]` 从正面站姿开始，最后两帧完全透明。`SCENES["mirror_out"]` 从透明画面开始，小可落地后恢复正面站姿。分别用 `Player(library, "mirror_in")` 和 `Player(library, "mirror_out")` 播放时，播放器会保留末帧。

`Frame.image` 是带透明背景的方图。放置图像时，将地面参考点加上 `offset`，再减去 `pivot2 / 2`，最后取整。调用 `pixel_actor.export.stage()` 可在固定舞台上合成单帧。

### 预览服务接口

| GET 请求示例 | 返回内容 |
| --- | --- |
| `/api/catalog` | 动作名称、表情名称和采样间隔 |
| `/api/frame?size=37&clip=random&seed=7&time_ms=960` | 指定时刻各尺寸的同帧图像、矩形、位移、地面高度和分段标记 |
| `/api/frames?size=37&clip=read&face=sparkle` | 完整片段的 PNG 图集、帧矩形、时间清单和分段标记 |
| `/api/animation.apng?size=37&clip=read&face=sparkle` | 指定动作和表情的 APNG 动画 |
| `/api/angles.png?size=37` | 八向静帧，附加 `&direction=right` 可单独获取右侧视图 |

`time_ms` 从 0 开始，必须小于该组的总时长。`travel_x` 是行走累计的水平位移。原尺寸预览从 `offset` 的横坐标中扣除这段位移，保留秋千的左右摆幅。

## 预制播放

预制播放器仅依赖 Python 标准库。各尺寸的 `manifest.json` 均使用格式版本 1。离线预览页读取 PNG 图集和 `data.js` 中的清单副本。

- `rectangles` 按图像编号给出 `atlas.png` 内各帧左上角的坐标与宽高。
- 解压 `frames.idx.zlib` 后，各帧的像素数据按图像编号排列。每帧按行存储 `size × size` 个单字节调色板索引，索引 0 表示透明。
- `stage` 和 `bounds` 分别表示完整舞台和可见范围。两个范围均包含左边界和上边界，不包含右边界和下边界。

以下示例按待机、跳跃、待机的顺序安排播放，获取第 3520 ms 的画面与截至该时刻的事件。

```python
from pixel_actor.playback import Library, Player

library = Library("review/25")
player = Player(library, "idle")
player.queue("jump")
player.queue("idle")
frame, events = player.advance_to(3520)
```

`Library.at()` 按片段内的时间定位帧。`Player` 在片段出口与下一段入口匹配时依次播放。

`frame.next_ms` 表示下一次画面或片段变化的绝对时刻。若该值为 `None`，播放器会停在末帧。

### 终端预览与布局

终端预览工具独立于 AkariBot CLI。请在仓库根目录运行以下命令，分别查看深色背景下的真彩色效果和浅色背景下的 256 色效果。

```sh
actor=packages/akari-bot-assets-brand/akaribot/assets/brand/pixel
.venv/bin/python -B -S "$actor/terminal_preview.py"
.venv/bin/python -B -S "$actor/terminal_preview.py" --light --256
```

`pixel_actor.terminal.blocks()` 用半块字符 `▀` 和 `▄` 表示上下两个像素。舞台高度为奇数时，最后一个像素行的下方补透明像素。实际字形与行间缝隙取决于终端和字体。

| 画布边长 | 站立占用（列 × 行） | 原地跳跃占用（列 × 行） |
| --- | --- | --- |
| 25 像素 | 25 × 13 | 25 × 14 |
| 32 像素 | 32 × 16 | 32 × 18 |
| 50 像素 | 50 × 25 | 50 × 28 |
| 100 像素 | 100 × 50 | 100 × 56 |

在 TUI 中显示人物时，请先为文字与控件预留空间，再按片段的 `stage` 选择尺寸。若剩余空间不足，可隐藏人物。播放时按 `frame.next_ms` 安排下一次刷新，页面隐藏时暂停刷新。

`jump.apng` 保持人物的原始尺寸，在舞台上方预留起跳空间。需要固定方形画布时，可使用 `compact_jump.apng`。
