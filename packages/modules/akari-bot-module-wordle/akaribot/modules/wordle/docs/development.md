---
title: 安装与开发
---

# wordle：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-wordle
```

管理员在会话中执行 <CommandInline command="module enable wordle" /> 后启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

命令对所有用户开放，适用于全部已接入平台：

- 图片渲染依赖 `akari-bot-assets-fonts` 提供的字体。
- 平台不支持图片消息时，每回合与对局结束改以文本棋盘回复。
- 花瓣奖励仅在实例启用花瓣系统时生效。

## 数据表

<ModuleData />

对局状态与冷却时间保存在进程内存中。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-wordle" />

词表随包分发在 `assets/answers.txt` 与 `assets/words.txt`。对局判定与剑桥词典链接拼接均在本机完成。
