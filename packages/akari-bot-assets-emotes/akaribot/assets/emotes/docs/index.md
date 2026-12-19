# 表情资源

`akari-bot-assets-emotes` 提供 AkariBot 使用的表情 GIF，按使用场景分为 3 组。`akari-bot-core[full]` 默认包含该包。运行 `akaribot init --minimal` 时，CLI 不会安装该包。

未安装表情资源时，机器人会自动跳过错误配图与输入状态提示，仍正常回复消息。

## 资源目录

| 目录 | 用途 |
| --- | --- |
| `common/` | 常规表情发送 |
| `captcha_held/` | 按钮验证码的表情模式，以表情中手持的物品作为答案判定依据 |
| `typing/` | QQBot 群聊输入状态提示 |

表情素材由 [EmoteLab](https://emotelab.app/) 制作。

## 安装与使用

若需要单独安装该包，请在实例虚拟环境中执行以下命令：

```sh
uv pip install akari-bot-assets-emotes
```

调用方通过 `emotes_dir()` 获取表情资源根目录，`common`、`captcha_held` 与 `typing` 均位于该目录下。以下示例展示如何获取验证码表情目录：

```python
from akaribot.assets.emotes import emotes_dir

captcha = emotes_dir() / "captcha_held"
```

主要调用方：

- core 的错误钩子使用 `common/` 为错误提示配图。
- `akari-bot-module-captcha` 使用 `captcha_held/` 生成按钮验证码。
- `akari-bot-adapter-qqbot` 使用 `typing/` 发送输入状态提示。

资源包缺失时，调用方会跳过错误配图或输入状态提示，继续正常执行命令。

## 维护约定

- 新增或替换 GIF 时，应维持各目录的既定用途：
  - 验证码素材（`captcha_held/`）必须能通过表情中手持的物品区分答案。
  - 输入状态素材（`typing/`）必须控制单张图片的体积与帧数。
- 调用方按文件名拼接资源路径，重命名文件会导致路径失效。调整前应先检索 `emotes_dir()` 的调用位置。
- 表情 GIF 直接以二进制文件存放在仓库中，各目录按各自的发送速率要求单独处理，避免为压缩体积统一转码。

## 许可证

该包以 AGPL-3.0 协议分发，许可证文件位于包根目录的 `LICENSE`。表情制作来源参见 `akaribot/assets/emotes/README.md`。重新分发或修改素材时，必须保留该来源说明。
