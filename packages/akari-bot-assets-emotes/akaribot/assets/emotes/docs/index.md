# 表情资源

`akari-bot-assets-emotes` 提供 AkariBot 使用的表情 GIF，按使用场景分为三组。`akari-bot-core[full]` 默认包含本包，执行 `akaribot init --minimal` 时不安装本包。未安装表情资源时，机器人会自动跳过错误配图与输入状态提示，仍正常回复消息。

## 内容物

| 目录 | 用途 |
| --- | --- |
| `common/` | 常规表情发送 |
| `captcha_held/` | 按钮验证码的表情模式，以表情中手持的物品作为答案判定依据 |
| `typing/` | QQBot 群聊输入状态提示 |

表情素材由 [EmoteLab](https://emotelab.app/) 制作。

## 安装与定位

```sh
uv pip install akari-bot-assets-emotes
```

```python
from akaribot.assets.emotes import emotes_dir

captcha = emotes_dir() / "captcha_held"
```

`emotes_dir()` 返回本包资源的根目录，`common`、`captcha_held`、`typing` 均在其下。

主要调用方：

- core 的错误钩子使用 `common/` 为错误提示配图。
- `akari-bot-module-captcha` 使用 `captcha_held/` 生成按钮验证码。
- `akari-bot-adapter-qqbot` 使用 `typing/` 发送输入状态。

资源包缺失时，调用方跳过配图或输入状态，不阻断命令本身。

## 维护约定

- 新增或替换 GIF 时，应当保持各目录的用途不变。验证码素材必须能通过表情中手持的物品区分答案，输入状态素材必须控制单张图片的体积与帧数。
- 调用方按文件名拼接资源路径，重命名文件会影响现有调用方。调整前应先检索 `emotes_dir()` 的调用位置。
- 表情是二进制资源，不通过代码生成。仓库不因压缩体积而执行统一转码，各目录按自身的发送速率要求处理。

## 许可证

本包以 AGPL-3.0 协议分发，许可证文件位于包根目录的 `LICENSE`。表情制作来源参见包内 `README.md`。重新分发或修改素材时必须保留该来源说明。
