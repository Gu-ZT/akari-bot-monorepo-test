---
title: 安装与开发
---

# cytoid：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

运行以下命令安装包：

```bash
akaribot module add akari-bot-module-cytoid
```

管理员在会话中执行 <CommandInline command="module enable cytoid" /> 后生效。

## 配置项

<ModuleConfig />

## 权限与平台能力

全部命令均为公开权限。账号绑定记录按发送者的 Union ID 存储，跨平台和跨群聊共享。

成绩图片使用包内字体与难度图标渲染，曲目名称使用字体资源包中的 Noto Sans CJK DemiLight。曲目封面按需下载至实例缓存目录，后续查询直接复用本地缓存。

## 数据表

<ModuleData :list="false" />

模块使用 1 张数据表：

| 表 | 内容 |
| --- | --- |
| `module_cytoid_bind_info` | 发送者 Union ID（主键）与绑定的 Cytoid 用户名记录 |

迁移脚本 `0002_union_id` 将主键列 `sender_id` 重命名为 `union_id` 并保留原有数据。由于 `manifest.toml` 已声明 `migrations` 目录，模块升级时会自动执行迁移。

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-cytoid" />

玩家资料与关卡信息取自 `services.cytoid.io` 的 HTTP 接口，成绩记录经由其 `/graphql` 端点查询。
