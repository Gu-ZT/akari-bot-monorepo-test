---
title: 安装与开发
---

# wordle：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

请执行以下命令安装此模块：

```bash
akaribot module add akari-bot-module-wordle
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable wordle" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块的命令对所有用户公开，适用于全部已接入平台。

说明：

- 图片模式依赖 `akari-bot-assets-fonts` 提供的字体。
- 目标平台不支持发送图片时，机器人会在每次提交猜测与对局结束时以文本棋盘形式回复。
- 花瓣奖励仅在实例启用花瓣系统时生效。

## 数据表

<ModuleData />

对局状态与冷却时间均保存在进程内存中。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-wordle" />

答案词表与可提交词表随模块安装包分发，分别位于 `assets/answers.txt` 与 `assets/words.txt`。对局计算与词典链接拼接均在本机完成，链接指向剑桥词典网站。
