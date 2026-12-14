---
title: 安装与开发
---

# cytoid：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

```bash
akaribot module add akari-bot-module-cytoid
```

安装完成后，管理员需要在会话中执行 `module enable cytoid` 启用模块。

## 配置项

<ModuleConfig />

## 权限与平台能力

绑定信息按照发送者的 Union ID 保存，不随平台或群聊变动。

成绩图使用包内字体与难度图标渲染，其中的简体中文采用资源包中的 Noto Sans CJK DemiLight 字体。曲绘按需下载至实例缓存目录，重复查询时直接复用已缓存的文件。

## 数据表

<ModuleData tables="module_cytoid_bind_info" :list="false" />

| 表 | 内容 |
| --- | --- |
| `module_cytoid_bind_info` | 发送者 Union ID（主键）与绑定的 Cytoid 用户名记录 |

版本迁移 `0002_union_id` 将绑定数据表的主键列重命名为 `union_id`，并保留原平台 ID 的取值。`manifest.toml` 声明了 `migrations` 目录，升级模块时会自动执行其中的迁移脚本。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-cytoid" />

外部服务为 `services.cytoid.io` 的 REST 接口（资料、关卡信息）与 `/graphql` 端点（成绩记录）。
