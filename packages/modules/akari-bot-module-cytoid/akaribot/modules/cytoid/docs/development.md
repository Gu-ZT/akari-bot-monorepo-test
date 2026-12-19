---
title: 安装与开发
---

# cytoid：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

使用以下命令安装此模块：

```bash
akaribot module add akari-bot-module-cytoid
```

安装后，管理员需要在会话中执行 <CommandInline command="module enable cytoid" /> 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

此模块提供的所有命令均为公开权限。绑定信息按发送者的 Union ID 保存，在各平台与群聊间共享。

成绩图片使用包内字体与难度图标渲染，其中的曲目名称采用字体资源包中的 Noto Sans CJK DemiLight 字体。曲目封面按需下载至实例缓存目录，重复查询时直接复用已缓存的文件。

## 数据表

<ModuleData :list="false" />

下表列出此模块使用的数据表及其用途：

| 表 | 内容 |
| --- | --- |
| `module_cytoid_bind_info` | 发送者 Union ID（主键）与绑定的 Cytoid 用户名记录 |

数据库迁移 `0002_union_id` 将绑定数据表的主键列 `sender_id` 重命名为 `union_id`，并保留原有取值。`manifest.toml` 声明了 `migrations` 目录，升级模块时会自动执行其中的迁移脚本。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-cytoid" />

此模块调用 `services.cytoid.io` 的 HTTP 接口获取玩家资料与关卡信息，并通过 `/graphql` 端点查询成绩记录。
