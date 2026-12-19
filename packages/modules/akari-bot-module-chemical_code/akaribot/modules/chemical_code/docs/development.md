---
title: 安装与开发
---

# chemical-code：安装与开发

<!-- @include: @/_snippets/developer-notice.md -->

## 安装

使用 CLI 安装包：

```bash
akaribot module add akari-bot-module-chemical_code
```

由管理员在目标会话执行 <CommandInline command="module enable chemical-code" /> 启用。

## 配置项

<ModuleConfig />

## 权限与平台能力

所有命令均为公开权限。运行对局需要平台支持发送图片消息与等待后续回复。

随机出题时，PubChem 化合物编号（CID）的取值范围为 1 至 200000000。模块会向 PubChem 请求对应化合物的分子结构表达式（SMILES）属性，失败后最多重试至共 3 次请求。

结构图由 `rdkit` 配合内置元素配色表渲染，写入临时缓存目录后以图片消息发送。对局状态按会话隔离，保存在键为 `chemical_code` 的 `PlayState` 中。

## 数据表

<ModuleData />

## 依赖与外部服务

<PackageDependencies package="akari-bot-module-chemical_code" />

第三方库职责：

- `rdkit`：解析与绘制分子结构，首次出题时按需导入。
- `Pillow`：将渲染结果保存为图片文件，首次出题时按需导入。
- `tenacity`：控制 PubChem 请求重试。

化合物数据来自 PubChem PUG REST 接口（`pubchem.ncbi.nlm.nih.gov/rest/pug`）。
