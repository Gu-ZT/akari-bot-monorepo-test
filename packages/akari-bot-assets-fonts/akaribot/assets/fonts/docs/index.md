# 字体资源

`akari-bot-assets-fonts` 提供绘制图片所需的字体文件。源码运行与 wheel 安装时字体所在的磁盘位置不同，因此调用方统一通过 `fonts_dir()` 获取目录路径。

## 包内文件

| 文件 | 用途 |
| --- | --- |
| `Noto Sans CJK Bold.otf` | 中文与符号的粗体渲染 |
| `Noto Sans CJK DemiLight.otf` | 中文与符号的细体渲染 |
| `Noto Sans Symbols2 Regular.ttf` | 符号补充字形 |
| `LICENSE` | SIL Open Font License 1.1 全文与来源说明 |
| `manifest.toml` | 包说明清单，声明清单结构版本与兼容的 core API 版本范围 |

## 安装与定位

需要绘制中文图片的模块（例如 `cytoid`、`phigros`、`maimai`、`wordle`）已将该包列为依赖，安装这些模块时会自动安装。也可单独安装：

```sh
uv pip install akari-bot-assets-fonts
```

调用方通过 `fonts_dir()` 获取字体资源根目录，所有字体文件均直接存放在该目录下。例如拼接粗体字体路径：

```python
from akaribot.assets.fonts import fonts_dir

bold = fonts_dir() / "Noto Sans CJK Bold.otf"
```

## 查找顺序

core 的 `find_font(name)` 依次查找 3 个位置：

1. 该资源包。
2. 实例的 `data/fonts/` 目录，用于存放自定义字体。
3. 系统字体，按已知字体族候选列表查找。

3 个位置均未找到时，`find_font` 抛出 `FontNotFoundError`，并在异常信息中提示安装资源包、将字体放入实例目录或安装系统字体。

Docker 镜像已安装 `fonts-noto-cjk` 等系统字体，`find_font` 可以在第 3 级匹配到对应字体族，因此未安装该资源包时图片仍可能渲染成功。系统字体候选列表仅收录包含汉字字形的字体族，避免中文被渲染为方框。

## 维护约定

- 字体按原样分发，保留原始编码与完整字形表，以保证渲染兼容性。
- 新增字体时，必须同步更新 `find_font` 的已知字体族映射（`core/utils/font.py` 中的 `SYSTEM_FAMILIES`），否则在系统字体层级无法查询到该字体。
- `find_font` 按文件名查找字体，重命名字体文件会影响所有调用方。
- `LICENSE` 必须随字体资源一同分发。

## 许可证

字体来源于 [noto-cjk](https://github.com/googlefonts/noto-cjk) 与 [source-han-sans](https://github.com/adobe-fonts/source-han-sans)，版权归 Google, Inc. 与 Adobe, Inc. 所有，按 SIL Open Font License 1.1 授权。该包许可证为 `OFL-1.1`，与仓库主体的 AGPL-3.0 许可证不同。`LICENSE` 中的全文与来源说明必须保留。
